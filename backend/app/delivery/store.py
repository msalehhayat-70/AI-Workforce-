"""Postgres wala DeliveryStore (SQLAlchemy). Logic sql.py aur pump.py mein hai; yahan sirf jorna."""
import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.delivery import sql
from app.delivery.pump import DeliveryClaim


class DbDeliveryStore:
    def __init__(self, sessions: sessionmaker) -> None:
        self._sf = sessions

    def _event(self, db: Any, task_id: Any, type_: str, message: str) -> None:
        db.execute(
            text("INSERT INTO events (task_id, type, message, payload) VALUES (:t, :ty, :m, CAST('{}' AS jsonb))"),
            {"t": task_id, "ty": type_, "m": message},
        )

    def fail_stale(self) -> int:
        with self._sf() as db:
            rows = db.execute(text(sql.FAIL_STALE)).all()
            for r in rows:
                self._event(db, r.task_id, "delivery_failed", "The delivery was interrupted and it is not known whether it was sent.")
            db.commit()
            return len(rows)

    def claim(self, lease_seconds: int) -> DeliveryClaim | None:
        with self._sf() as db:
            r = db.execute(text(sql.CLAIM_DELIVERY), {"lease_seconds": lease_seconds}).first()
            if r is None:
                db.rollback()
                return None
            db.commit()
            payload = r.payload if isinstance(r.payload, dict) else json.loads(r.payload)
            return DeliveryClaim(str(r.id), str(r.task_id), r.action_type, payload, r.delivery_attempts)

    def mark_sent(self, approval_id: str) -> bool:
        with self._sf() as db:
            r = db.execute(text(sql.MARK_SENT), {"id": uuid.UUID(approval_id)}).first()
            if r is None:
                db.rollback()
                return False
            self._event(db, r.task_id, "delivery_sent", "The result was sent.")
            db.commit()
            return True

    def mark_failed(self, approval_id: str, error: str, retry_in_seconds: int | None) -> bool:
        with self._sf() as db:
            r = db.execute(text(sql.MARK_FAILED), {"id": uuid.UUID(approval_id), "error": error, "retry_in_seconds": retry_in_seconds}).first()
            if r is None:
                db.rollback()
                return False
            if r.delivery_status == "failed":
                self._event(db, r.task_id, "delivery_failed", error)
            db.commit()
            return True
