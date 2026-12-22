"""Tasks ka business logic. Har function user_id leta hai: doosre user ka task kabhi nazar nahi aata (404)."""
import uuid
from decimal import Decimal

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import Event, Task, TaskStep
from app.llm import sql as llm_sql
from app.services import file_service
from app.services.task_sql import RETRY_TASK
from app.schemas.task import TERMINAL_STATUSES, TaskCreate, UsageOut

ACTIVE_STATUSES = ("queued", "planning", "waiting_input", "running", "waiting_approval", "needs_review")


def _not_found() -> AppError:
    # Doosre user ka task aur na-maujood task: ek jaisa jawab, taake id ka andaza na lag sake.
    return AppError("TASK_NOT_FOUND", "Task nahi mila", 404)


def create_task(db: Session, user_id: uuid.UUID, data: TaskCreate, max_active: int, delivery_options: dict[str, bool] | None = None) -> Task:
    active = db.scalar(
        select(func.count()).select_from(Task).where(Task.user_id == user_id, Task.status.in_(ACTIVE_STATUSES))
    )
    if (active or 0) >= max_active:
        raise AppError(
            "TOO_MANY_ACTIVE_TASKS",
            f"Ek waqt mein {max_active} se zyada active tasks nahi ho sakte. Pehle kuch khatam ya cancel karein",
            429,
        )
    if data.delivery is not None and not (delivery_options or {}).get(data.delivery.channel):
        raise AppError("DELIVERY_NOT_CONFIGURED", f"{data.delivery.channel.capitalize()} delivery is not set up on this server.", 422)
    task = Task(user_id=user_id, title=data.title, request=data.request, budget_usd=data.budget_usd, delivery=data.delivery.model_dump() if data.delivery else None)
    db.add(task)
    db.flush()  # task.id chahiye event ke liye
    if data.file_id is not None:
        try:
            file_service.attach_to_task(db, user_id, data.file_id, task.id)  # usi transaction mein: file ya dono, ya kuch nahi
        except AppError:
            db.rollback()
            raise
    db.add(Event(task_id=task.id, type="task_created", message="Task created and queued" + (" with a data file" if data.file_id else "")))
    db.commit()
    db.refresh(task)
    return task


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_tasks(
    db: Session, user_id: uuid.UUID, *, status: str | None, q: str | None, page: int, page_size: int
) -> tuple[list[Task], int]:
    where = [Task.user_id == user_id]
    if status:
        where.append(Task.status == status)
    if q and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        where.append(Task.title.ilike(pattern, escape="\\") | Task.request.ilike(pattern, escape="\\"))
    total = db.scalar(select(func.count()).select_from(Task).where(*where)) or 0
    rows = db.scalars(
        select(Task)
        .where(*where)
        .order_by(Task.created_at.desc(), Task.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    return list(rows), total


def get_task(db: Session, user_id: uuid.UUID, task_id: uuid.UUID) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
    if task is None:
        raise _not_found()
    return task


def get_steps(db: Session, task_id: uuid.UUID) -> list[TaskStep]:
    return list(db.scalars(select(TaskStep).where(TaskStep.task_id == task_id).order_by(TaskStep.created_at, TaskStep.id)))


def get_usage(db: Session, task_id: uuid.UUID) -> UsageOut:
    row = db.execute(text(llm_sql.USAGE_SUMMARY), {"task_id": task_id}).one()
    return UsageOut(calls=row.calls, input_tokens=row.input_tokens, output_tokens=row.output_tokens, cost_usd=float(row.cost_usd))


def list_events(db: Session, task_id: uuid.UUID, after: int = 0, limit: int = 200) -> list[Event]:
    """Task ka activity log (purana pehle). Ownership check caller `get_task` se kar chuka hota hai."""
    return list(db.scalars(select(Event).where(Event.task_id == task_id, Event.id > after).order_by(Event.id).limit(limit)))


def cancel_task(db: Session, user_id: uuid.UUID, task_id: uuid.UUID) -> Task:
    """Atomic UPDATE: sirf non-terminal task cancel hota hai, race mein bhi ek hi jeet-ta hai."""
    updated = db.execute(
        update(Task)
        .where(Task.id == task_id, Task.user_id == user_id, Task.status.notin_(TERMINAL_STATUSES))
        .values(status="cancelled", completed_at=func.now(), locked_until=None)
        .returning(Task.id)
    ).first()
    if updated is None:
        db.rollback()
        task = get_task(db, user_id, task_id)  # 404 agar apna nahi
        raise AppError("TASK_ALREADY_FINISHED", f"Task pehle se {task.status} hai, cancel nahi ho sakta", 409)
    db.add(Event(task_id=task_id, type="task_cancelled", message="Task cancelled by you"))
    db.commit()
    return get_task(db, user_id, task_id)


def retry_task(db: Session, user_id: uuid.UUID, task_id: uuid.UUID, budget_usd: Decimal | None, max_active: int) -> Task:
    """Failed task ko dobara queue mein daalta hai. Complete ho chuke steps bache rehte hain, worker sirf baqi steps chalata hai (resume)."""
    active = db.scalar(select(func.count()).select_from(Task).where(Task.user_id == user_id, Task.status.in_(ACTIVE_STATUSES)))
    if (active or 0) >= max_active:
        raise AppError("TOO_MANY_ACTIVE_TASKS", f"Ek waqt mein {max_active} se zyada active tasks nahi ho sakte. Pehle kuch khatam ya cancel karein", 429)
    row = db.execute(text(RETRY_TASK), {"id": task_id, "user_id": user_id, "budget": budget_usd}).first()
    if row is None:
        db.rollback()
        task = get_task(db, user_id, task_id)  # 404 agar apna nahi
        raise AppError("TASK_NOT_RETRYABLE", f"Sirf failed task dobara chalaya ja sakta hai (ye {task.status} hai)", 409)
    raised = budget_usd is not None and Decimal(row.budget_usd) == budget_usd
    db.add(Event(task_id=task_id, type="task_retry_requested", message="Retry requested: finished steps are kept and the rest run again" + (f" with a budget of ${row.budget_usd:.2f}." if raised else ".")))
    db.commit()
    return get_task(db, user_id, task_id)
