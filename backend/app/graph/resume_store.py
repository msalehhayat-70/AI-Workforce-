"""Resume ka database wala hissa: plan aur steps padho, adhoore steps dobara pending karo (fenced), event likho."""
import json
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.graph import sql
from app.graph.resume import ResumePoint, build_resume
from app.worker import sql as worker_sql
from app.worker.runner import Claim, TaskAborted


class DbResumeStore:
    def __init__(self, session_factory: "sessionmaker[Session]") -> None:
        self._sf = session_factory

    def load(self, claim: Claim) -> ResumePoint | None:
        task_id = uuid.UUID(claim.id)
        with self._sf() as db:
            plan_json = db.execute(text(sql.LOAD_PLAN), {"id": task_id}).scalar()
            rows = [(r.step_key, r.status, r.output) for r in db.execute(text(sql.LOAD_STEP_ROWS), {"id": task_id})]
            point = build_resume(plan_json, rows)
            if point is None:
                db.rollback()
                return None
            if point.reset:
                reset = [r.step_key for r in db.execute(text(sql.RESET_STEPS), {"id": task_id, "attempt": claim.attempt})]
                if not reset:  # fenced: task ab hamara nahi
                    db.rollback()
                    raise TaskAborted(claim.id)
                point = ResumePoint(point.plan, point.done, sorted(reset))
            kept, total = len(point.done), len(point.plan.steps)
            left = total - kept
            message = f"Resuming: {kept} of {total} step{'s' if total != 1 else ''} already finished, {left} left to run."
            db.execute(
                text(worker_sql.INSERT_EVENT),
                {"task_id": task_id, "type": "task_resumed", "message": message, "payload": json.dumps({"kept": kept, "rerun": len(point.reset), "left": left, "total": total})},
            )
            db.commit()
            return point
