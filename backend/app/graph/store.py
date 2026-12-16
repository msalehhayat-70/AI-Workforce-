"""Steps ka database wala hissa. Har tabdeeli + uska event ek chhoti transaction mein; har call apna session leti hai, is liye
parallel steps (alag threads) ek dusre se nahi takrate."""
import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.graph import sql
from app.graph.qa_rows import qa_rows
from app.manager.plan import PlanStep
from app.worker.runner import Claim


class DbStepSink:
    def __init__(self, session_factory: "sessionmaker[Session]", claim: Claim) -> None:
        self._sf = session_factory
        self._claim = claim

    def _apply(
        self, query: str, step: PlanStep, type_: str, message: str, payload: dict[str, Any] | None = None, reviews: list[dict[str, Any]] | None = None, **params: Any
    ) -> bool:
        task_id = uuid.UUID(self._claim.id)
        with self._sf() as db:
            row = db.execute(
                text(query), {"id": task_id, "attempt": self._claim.attempt, "step_key": step.id, **params}
            ).first()
            if row is None:
                db.rollback()
                return False
            db.execute(
                text(sql.STEP_EVENT),
                {"task_id": task_id, "step_id": row.id, "type": type_, "message": message, "payload": json.dumps(payload) if payload else None},
            )
            for review in reviews or []:  # QA ki history usi transaction mein (step khatam hua to reviews bhi, warna kuch nahi)
                db.execute(text(sql.INSERT_QA_REVIEW), {"step_id": row.id, **review})
            db.commit()
            return True

    def started(self, step: PlanStep) -> bool:
        return self._apply(sql.START_STEP, step, "step_started", f"Step {step.id} ({step.agent}) started.")

    def finished(self, step: PlanStep, output: dict[str, Any]) -> bool:
        return self._apply(sql.FINISH_STEP, step, "step_completed", f"Step {step.id} ({step.agent}) finished.", reviews=qa_rows(output), output=json.dumps(output))

    def failed(self, step: PlanStep, error: str) -> bool:
        return self._apply(sql.FAIL_STEP, step, "step_failed", f"Step {step.id} ({step.agent}) failed: {error}", error=error)

    def skipped(self, step: PlanStep, reason: str) -> bool:
        return self._apply(sql.SKIP_STEP, step, "step_skipped", f"Step {step.id} ({step.agent}) was skipped: {reason}", error=reason)
