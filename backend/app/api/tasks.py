import uuid
from functools import lru_cache
from typing import Annotated

from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.models import Task, User
from app.db.session import get_db, get_sessionmaker
from app.schemas.task import RetryRequest, EventList, EventOut, FileRef, StepOut, TaskCreate, TaskDetail, TaskList, TaskOut, TaskStatus
from app.reports import service as report_service
from app.services import file_service, task_service
from app.streaming.limiter import StreamLimiter
from app.streaming.sse import parse_last_event_id, stream_task
from app.streaming.store import fetch_snapshot

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _detail(db: Session, task: Task) -> TaskDetail:
    out = TaskDetail.model_validate(task)
    out.steps = [StepOut.model_validate(s) for s in task_service.get_steps(db, task.id)]
    out.usage = task_service.get_usage(db, task.id)
    attached = file_service.for_task(db, task.id)
    out.file = FileRef.model_validate(attached) if attached else None
    return out


@router.post("", response_model=TaskOut, status_code=202)
def create_task(
    body: TaskCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Task:
    """202 Accepted: task queue mein gaya, kaam baad mein (worker) hoga."""
    return task_service.create_task(db, user.id, body, settings.max_active_tasks_per_user, {"email": settings.email_enabled, "webhook": settings.webhook_enabled})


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


@router.get("/{task_id}/report")
def download_report(
    task_id: uuid.UUID,
    format: Literal["pdf", "docx"] = "pdf",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Khatam ya tayyar task ka report (PDF ya Word). Saved natije se on demand banta hai; dusre ka task 404, tayyar na ho to 409."""
    body, filename, media = report_service.generate(db, user.id, task_id, format)
    return Response(content=body, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{filename}"',  # filename sirf [a-z0-9-] se banta hai (slug), header injection nahi
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/{task_id}/cancel", response_model=TaskDetail)
def cancel_task(task_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> TaskDetail:
    return _detail(db, task_service.cancel_task(db, user.id, task_id))


@router.post("/{task_id}/retry", response_model=TaskDetail, status_code=202)
def retry_task(
    task_id: uuid.UUID,
    body: RetryRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TaskDetail:
    """Failed task wahin se dobara: complete steps bache rehte hain, baqi dobara chalte hain. Budget sirf barh sakta hai."""
    task = task_service.retry_task(db, user.id, task_id, body.budget_usd if body else None, settings.max_active_tasks_per_user)
    return _detail(db, task)


@router.get("/{task_id}/events", response_model=EventList)
def task_events(
    task_id: uuid.UUID,
    after: Annotated[int, Query(ge=0)] = 0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventList:
    """Activity log. `after` = last dekhi hui event id (sirf naye chahiye hon to). Live updates ke liye `/stream`."""
    task_service.get_task(db, user.id, task_id)  # doosre ka task = 404
    return EventList(items=[EventOut.model_validate(e) for e in task_service.list_events(db, task_id, after)])


@lru_cache
def get_stream_limiter() -> StreamLimiter:
    return StreamLimiter(get_settings().max_streams_per_user)


@router.get("/{task_id}/stream")
async def stream_events(
    task_id: uuid.UUID,
    after: Annotated[int, Query(ge=0)] = 0,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    limiter: StreamLimiter = Depends(get_stream_limiter),
) -> StreamingResponse:
    """Server-Sent Events: task ke events (`task_event`) aur status/steps (`progress`) live. Khatam par `end`.

    Auth normal Bearer header se (browser ka EventSource header nahi bhej sakta, is liye frontend fetch se parhta hai).
    `Last-Event-ID` (ya `after`) se reconnect wahin se. Delivery at-least-once: client event id se duplicate hataye.
    """
    task_service.get_task(db, user.id, task_id)  # doosre ka task = 404, stream shuru hone se pehle
    db.close()  # connection pool ko wapas: stream 5 minute chal sakti hai, connection pakad ke nahi rakhna
    lease = limiter.lease(user.id)
    if lease is None:
        raise AppError("TOO_MANY_STREAMS", "Bohat si live streams khuli hain, kuch band kar ke dobara koshish karein", 429)

    session_factory = get_sessionmaker()

    async def fetch(cursor: int):
        return await run_in_threadpool(fetch_snapshot, session_factory, task_id, cursor)

    async def body():
        try:
            async for chunk in stream_task(
                fetch,
                after=max(after, parse_last_event_id(last_event_id)),
                poll_seconds=settings.stream_poll_seconds,
                heartbeat_seconds=settings.stream_heartbeat_seconds,
                max_seconds=settings.stream_max_seconds,
            ):
                yield chunk
        finally:
            lease.release()  # client chala gaya ho (cancel) tab bhi hadd wapas

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        background=BackgroundTask(lease.release),  # generator kabhi shuru hi na hua ho to bhi
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )
