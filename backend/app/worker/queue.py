"""Queue ka database wala hissa (SQLAlchemy). SQL `sql.py` mein hai. Har operation apni chhoti transaction hai:
task ki tabdeeli aur uska event ek saath commit hote hain, ya dono nahi."""
import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.delivery import sql as delivery_sql
from app.delivery.message import build_payload
from app.worker import sql
from app.worker.runner import Claim


class DbQueue:
    def __init__(self, session_factory: "sessionmaker[Session]", *, max_attempts: int, lease_seconds: int) -> None:
        self._sf = session_factory
        self._max_attempts = max_attempts
        self._lease = lease_seconds

    @staticmethod
    def _event(db: Session, task_id: Any, type_: str, message: str, payload: dict[str, Any] | None = None) -> None:
        db.execute(
            text(sql.INSERT_EVENT),
            {"task_id": task_id, "type": type_, "message": message, "payload": json.dumps(payload) if payload else None},
        )

    def _fenced(
        self, query: str, claim: Claim, type_: str, message: str, payload: dict[str, Any] | None = None, **params: Any
    ) -> bool:
        """Fenced UPDATE + event ek transaction mein. 0 rows = task ab hamara nahi, kuch likha nahi jata."""
        with self._sf() as db:
            row = db.execute(text(query), {"id": uuid.UUID(claim.id), "attempt": claim.attempt, **params}).first()
            if row is None:
                db.rollback()
                return False
            if type_:
                self._event(db, row.id, type_, message, payload)
            db.commit()
            return True

    def fail_exhausted(self) -> list[str]:
        with self._sf() as db:
            rows = db.execute(text(sql.FAIL_EXHAUSTED), {"max_attempts": self._max_attempts}).all()
            for r in rows:
                self._event(db, r.id, "task_failed", "The worker stopped before finishing this task.")
            db.commit()
            return [str(r.id) for r in rows]

    def claim_next(self) -> Claim | None:
        with self._sf() as db:
            row = db.execute(
                text(sql.CLAIM_NEXT), {"max_attempts": self._max_attempts, "lease_seconds": self._lease}
            ).first()
            if row is None:
                db.rollback()
                return None
            self._event(db, row.id, "task_claimed", f"A worker picked up the task (attempt {row.run_attempt}).")
            db.commit()
            return Claim(id=str(row.id), user_id=str(row.user_id), title=row.title, request=row.request, attempt=row.attempts, run_attempt=row.run_attempt)

    def mark_running(self, claim: Claim) -> bool:
        return self._fenced(sql.MARK_RUNNING, claim, "task_started", "Work started.", lease_seconds=self._lease)

    def heartbeat(self, claim: Claim, message: str | None = None) -> bool:
        return self._fenced(
            sql.HEARTBEAT, claim, "task_progress" if message else "", message or "", lease_seconds=self._lease
        )

    def complete(self, claim: Claim, result: dict[str, Any]) -> bool:
        """Task khatam. Agar user ne delivery chuni thi aur bhejne layak cheez hai to task `waiting_approval` mein jata hai
        aur pending approval banti hai; warna seedha `completed`. Bhejna sirf approve ke baad (delivery pump)."""
        result = dict(result)
        payload = build_payload(result.pop("deliverable", None))  # result mein lamba body nahi rakhte
        with self._sf() as db:
            row = db.execute(
                text(delivery_sql.COMPLETE_WITH_APPROVAL),
                {"id": uuid.UUID(claim.id), "attempt": claim.attempt, "result": json.dumps(result), "payload": json.dumps(payload) if payload else None},
            ).first()
            if row is None:
                db.rollback()
                return False
            if row.status == "waiting_approval":
                self._event(db, row.id, "approval_requested", "The result is ready. Review it and approve before it is sent.", {"channel": row.channel})
            else:
                self._event(db, row.id, "task_completed", "Task completed.", None)
            db.commit()
            return True

    def requeue(self, claim: Claim, reason: str) -> bool:
        return self._fenced(
            sql.REQUEUE, claim, "task_retry_scheduled", "The attempt failed. The task will be tried again.", {"error_type": reason}
        )

    def fail(self, claim: Claim, error: str) -> bool:
        return self._fenced(sql.FAIL, claim, "task_failed", error, result=json.dumps({"error": error}))
