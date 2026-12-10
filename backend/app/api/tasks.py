import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.models import Task, User
from app.db.session import get_db
from app.schemas.task import EventList, EventOut, StepOut, TaskCreate, TaskDetail, TaskList, TaskOut, TaskStatus
from app.services import task_service

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _detail(db: Session, task: Task) -> TaskDetail:
    out = TaskDetail.model_validate(task)
    out.steps = [StepOut.model_validate(s) for s in task_service.get_steps(db, task.id)]
    out.usage = task_service.get_usage(db, task.id)
    return out


@router.post("", response_model=TaskOut, status_code=202)
def create_task(
    body: TaskCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Task:
    """202 Accepted: task queue mein gaya, kaam baad mein (worker) hoga."""
    return task_service.create_task(db, user.id, body, settings.max_active_tasks_per_user)


@router.get("", response_model=TaskList)
def list_tasks(
    status: TaskStatus | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskList:
    rows, total = task_service.list_tasks(db, user.id, status=status, q=q, page=page, page_size=page_size)
    return TaskList(items=[TaskOut.model_validate(t) for t in rows], total=total, page=page, page_size=page_size)


@router.get("/{task_id}", response_model=TaskDetail)
def get_task(task_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> TaskDetail:
    return _detail(db, task_service.get_task(db, user.id, task_id))


@router.post("/{task_id}/cancel", response_model=TaskDetail)
def cancel_task(task_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> TaskDetail:
    return _detail(db, task_service.cancel_task(db, user.id, task_id))


@router.get("/{task_id}/events", response_model=EventList)
def task_events(
    task_id: uuid.UUID,
    after: Annotated[int, Query(ge=0)] = 0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventList:
    """Activity log. `after` = last dekhi hui event id (sirf naye chahiye hon to). Live SSE stream Day 13 mein aayegi."""
    task_service.get_task(db, user.id, task_id)  # doosre ka task = 404
    return EventList(items=[EventOut.model_validate(e) for e in task_service.list_events(db, task_id, after)])
