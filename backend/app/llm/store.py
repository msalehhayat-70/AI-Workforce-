"""Usage store ka database wala hissa (SQLAlchemy). SQL `sql.py` mein hai."""
import uuid
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.llm import sql
from app.llm.models import UsageRecord


class DbUsageStore:
    def __init__(self, session_factory: "sessionmaker[Session]") -> None:
        self._sf = session_factory

    def budget_and_spent(self, task_id: str) -> tuple[Decimal, Decimal]:
        with self._sf() as db:
            row = db.execute(text(sql.BUDGET_AND_SPENT), {"task_id": uuid.UUID(task_id)}).first()
        if row is None:
            raise LookupError(f"task {task_id} not found")
        return Decimal(row.budget_usd), Decimal(row.spent)

    def record(self, usage: UsageRecord) -> None:
        with self._sf() as db:
            db.execute(
                text(sql.INSERT_USAGE),
                {
                    "task_id": uuid.UUID(usage.task_id),
                    "step_id": uuid.UUID(usage.step_id) if usage.step_id else None,
                    "provider": usage.provider,
                    "model": usage.model,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "cost_usd": usage.cost_usd,
                    "latency_ms": usage.latency_ms,
                },
            )
            db.commit()
