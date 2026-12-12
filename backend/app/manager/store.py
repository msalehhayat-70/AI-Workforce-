"""Plan ka database wala hissa: tasks.plan + task_steps rows + plan_created event, ek hi transaction mein."""
import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.manager import sql
from app.manager.plan import Plan
from app.worker import sql as worker_sql
from app.worker.runner import Claim


class DbPlanStore:
    def __init__(self, session_factory: "sessionmaker[Session]") -> None:
        self._sf = session_factory

    def save(self, claim: Claim, plan: Plan) -> bool:
        """True agar plan likha gaya. False = task ab is worker ka nahi (kuch nahi likha gaya)."""
        task_id = uuid.UUID(claim.id)
        with self._sf() as db:
            row = db.execute(
                text(sql.SAVE_PLAN),
                {"id": task_id, "attempt": claim.attempt, "plan": plan.model_dump_json()},
            ).first()
            if row is None:
                db.rollback()
                return False
            db.execute(text(sql.DELETE_STEPS), {"id": task_id})
            for s in plan.steps:
                db.execute(
                    text(sql.INSERT_STEP),
                    {
                        "task_id": task_id,
                        "step_key": s.id,
                        "agent": s.agent,
                        "instruction": s.instruction,
                        "depends_on": json.dumps(s.depends_on),
                    },
                )
            payload: dict[str, Any] = {"steps": len(plan.steps), "source": plan.source}
            db.execute(
                text(worker_sql.INSERT_EVENT),
                {
                    "task_id": task_id,
                    "type": "plan_created",
                    "message": f"Plan created with {len(plan.steps)} step{'s' if len(plan.steps) != 1 else ''}.",
                    "payload": json.dumps(payload),
                },
            )
            db.commit()
            return True
