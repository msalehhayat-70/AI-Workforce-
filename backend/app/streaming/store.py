from __future__ import annotations

import uuid
from collections.abc import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.streaming import sql
from app.streaming.sse import Snapshot, StreamEvent


def fetch_snapshot(session_factory: Callable[[], Session], task_id: uuid.UUID, after: int) -> Snapshot | None:
    """Ek chhoti session: 3 read queries, phir connection wapas pool mein (stream ke dauran connection pakda nahi rehta)."""
    with session_factory() as db:
        row = db.execute(text(sql.TASK_STATUS), {"task_id": task_id}).first()
        if row is None:
            return None
        steps = tuple((str(r.id), r.status) for r in db.execute(text(sql.STEP_STATUSES), {"task_id": task_id}))
        events = tuple(
            StreamEvent(
                id=r.id,
                type=r.type,
                message=r.message,
                created_at=r.created_at.isoformat(),
                step_id=str(r.step_id) if r.step_id is not None else None,
            )
            for r in db.execute(text(sql.EVENTS), {"task_id": task_id, "after": after})
        )
        return Snapshot(status=row.status, steps=steps, events=events)
