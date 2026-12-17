"""SSE stream ka dil: pure async generator. Database/FastAPI se bandha nahi, is liye bina server ke test hota hai.

Delivery "at-least-once" hai: ek event dobara aa sakta hai (reconnect ya late commit par), kabhi gum nahi hona chahiye.
Client event `id` se duplicate hata deta hai.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("app.streaming")

TERMINAL = frozenset({"completed", "failed", "cancelled"})
RETRY_MS = 3000  # browser ko batata hai: stream toote to itni der baad dobara jodo


@dataclass(frozen=True)
class StreamEvent:
    id: int
    type: str
    message: str
    created_at: str  # ISO
    step_id: str | None = None  # step ka event ho to (timeline ke liye)

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "type": self.type, "message": self.message, "created_at": self.created_at, "step_id": self.step_id}


@dataclass(frozen=True)
class Snapshot:
    status: str
    steps: tuple[tuple[str, str], ...] = ()  # (step_id, status), plan ke order mein
    events: tuple[StreamEvent, ...] = field(default_factory=tuple)


Fetch = Callable[[int], Awaitable["Snapshot | None"]]


def sse_message(event: str, data: dict[str, Any], event_id: int | None = None) -> str:
    """Ek SSE message. JSON ek hi line mein jata hai (newline escape), is liye `data:` line kabhi toot-ti nahi."""
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, separators=(',', ':'), ensure_ascii=False)}\n\n"


def sse_comment(text: str = "ping") -> str:
    return f": {text}\n\n"


def parse_last_event_id(value: str | None) -> int:
    """Browser ka `Last-Event-ID` header. Ghalat/negative/bohat bara = 0 (shuru se)."""
    if value is None:
        return 0
    try:
        n = int(value.strip())
    except ValueError:
        return 0
    return n if 0 <= n < 2**62 else 0


async def stream_task(
    fetch: Fetch,
    *,
    after: int = 0,
    poll_seconds: float = 1.0,
    heartbeat_seconds: float = 15.0,
    max_seconds: float = 300.0,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> AsyncIterator[str]:
    start = last_beat = clock()
    cursor = after
    sent: set[int] = set()
    last_progress: tuple[str, tuple[tuple[str, str], ...]] | None = None
    terminal_seen = False

    yield f"retry: {RETRY_MS}\n\n"
    while True:
        try:
            snap = await fetch(cursor)
        except Exception:  # DB masla: stream saaf band, client dobara jorega. Secrets log mein nahi (sirf traceback).
            log.exception("stream fetch failed")
            yield sse_message("error", {"code": "STREAM_ERROR"})
            return
        if snap is None:
            yield sse_message("end", {"status": "missing"})
            return

        for e in sorted(snap.events, key=lambda x: x.id):  # SQL nayi rows pehle deta hai; client ko id ke order mein do
            if e.id in sent:
                continue
            sent.add(e.id)
            cursor = max(cursor, e.id)
            last_beat = clock()
            yield sse_message("task_event", e.as_dict(), event_id=e.id)

        progress = (snap.status, snap.steps)
        if progress != last_progress:
            last_progress = progress
            last_beat = clock()
            yield sse_message("progress", {"status": snap.status, "steps": [{"id": i, "status": s} for i, s in snap.steps]})

        if snap.status in TERMINAL:
            if terminal_seen:  # status aakhri dekhne ke baad ek round aur: us ke saath likhe events bhi chale jayen
                yield sse_message("end", {"status": snap.status})
                return
            terminal_seen = True
        elif clock() - start >= max_seconds:
            yield sse_message("reconnect", {})  # lambi connection band, client Last-Event-ID ke saath dobara jorega
            return
        elif clock() - last_beat >= heartbeat_seconds:
            last_beat = clock()
            yield sse_comment()
        await sleep(poll_seconds)
