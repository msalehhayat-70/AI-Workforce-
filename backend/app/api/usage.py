from datetime import datetime, time, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.usage import sql
from app.usage.summary import MAX_DAYS, MIN_DAYS, build_summary, window_start

router = APIRouter(tags=["usage"])


@router.get("/usage/summary")
def usage_summary(
    days: Annotated[int, Query(ge=MIN_DAYS, le=MAX_DAYS)] = 30,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    today = now.date()
    since = datetime.combine(window_start(days, today), time.min, tzinfo=timezone.utc)
    p = {"user_id": user.id, "since": since}
    totals = db.execute(text(sql.TOTALS), p).first()
    return build_summary(
        days, today, totals,
        db.execute(text(sql.BY_DAY), p).all(), db.execute(text(sql.BY_MODEL), p).all(),
        db.execute(text(sql.BY_AGENT), p).all(), db.execute(text(sql.TASK_STATUS), p).all(),
    )
