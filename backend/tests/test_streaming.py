"""Live stream: pure generator ko nakli fetch/sleep/clock ke saath chala kar test (na server, na database)."""
import asyncio
import json
import uuid

import pytest

from app.streaming.limiter import StreamLimiter
from app.streaming.sse import (
    Snapshot,
    StreamEvent,
    parse_last_event_id,
    sse_comment,
    sse_message,
    stream_task,
)


def ev(i: int, msg: str = "m") -> StreamEvent:
    return StreamEvent(id=i, type="step_started", message=msg, created_at="2026-12-11T10:00:00+00:00")


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    async def sleep(self, s: float) -> None:
        self.t += s


async def collect(script, *, after=0, poll=1.0, heartbeat=15.0, max_seconds=300.0, limit=200):
    """script: har fetch par agla Snapshot (ya None / Exception). Aakhri entry bar bar dohrayi jati hai."""
    clock = Clock()
    calls: list[int] = []
    n = 0

    async def fetch(cursor: int):
        nonlocal n
        calls.append(cursor)
        item = script[min(n, len(script) - 1)]
        n += 1
        if isinstance(item, Exception):
            raise item
        return item

    out: list[str] = []
    async for chunk in stream_task(fetch, after=after, poll_seconds=poll, heartbeat_seconds=heartbeat, max_seconds=max_seconds, sleep=clock.sleep, clock=clock):
        out.append(chunk)
        if len(out) > limit:
            break
    return out, calls


def parse(chunks):
    """Raw SSE chunks -> [(event, id, data)] (retry/comment chhor kar)."""
    msgs = []
    for c in chunks:
        if c.startswith((":", "retry:")):
            continue
        fields = dict(line.split(": ", 1) for line in c.strip().split("\n"))
        msgs.append((fields["event"], fields.get("id"), json.loads(fields["data"])))
    return msgs


def run(coro):
    return asyncio.run(coro)


# ---- format -----------------------------------------------------------------------------------------------------------
def test_sse_message_is_one_data_line_even_with_newlines_and_unicode():
    m = sse_message("task_event", {"message": "line1\nline2 ✓ \"q\""}, event_id=7)
    lines = m.split("\n")
    assert lines[0] == "id: 7" and lines[1] == "event: task_event"
    assert sum(1 for l in lines if l.startswith("data: ")) == 1  # newline escape hua, message toota nahi
    assert m.endswith("\n\n")
    assert json.loads(lines[2][6:])["message"] == "line1\nline2 ✓ \"q\""


def test_event_json_carries_step_id_for_the_timeline():
    e = StreamEvent(id=1, type="step_started", message="m", created_at="t", step_id="abc")
    assert e.as_dict()["step_id"] == "abc"
    assert StreamEvent(id=2, type="task_completed", message="m", created_at="t").as_dict()["step_id"] is None


def test_sse_message_without_id_has_no_id_line():
    assert "id:" not in sse_message("progress", {"a": 1})
    assert sse_comment() == ": ping\n\n"


@pytest.mark.parametrize("raw,expected", [(None, 0), ("12", 12), (" 12 ", 12), ("abc", 0), ("-5", 0), ("", 0), ("1" * 40, 0), ("3.5", 0)])
def test_parse_last_event_id_is_safe(raw, expected):
    assert parse_last_event_id(raw) == expected


# ---- stream -----------------------------------------------------------------------------------------------------------
def test_stream_sends_retry_first_then_events_and_progress_then_end():
    done = Snapshot("completed", (("s1", "completed"),), (ev(1), ev(2)))
    out, _ = run(collect([done]))
    assert out[0].startswith("retry: ")
    kinds = [k for k, _, _ in parse(out)]
    assert kinds == ["task_event", "task_event", "progress", "end"]
    assert parse(out)[0][1] == "1"  # SSE id = event id (Last-Event-ID resume ke liye)
    assert parse(out)[-1][2] == {"status": "completed"}


def test_progress_is_sent_only_when_status_or_steps_change():
    a = Snapshot("running", (("s1", "running"),))
    b = Snapshot("running", (("s1", "completed"),))
    done = Snapshot("completed", (("s1", "completed"),))
    out, _ = run(collect([a, a, a, b, b, done]))
    prog = [d for k, _, d in parse(out) if k == "progress"]
    assert [p["status"] for p in prog] == ["running", "running", "completed"]
    assert prog[1]["steps"] == [{"id": "s1", "status": "completed"}]  # steps ka badalna bhi progress hai


def test_duplicate_events_from_overlapping_polls_are_sent_once():
    """SQL pichli 10s ki events dobara deta hai (late commit ke liye); generator ek hi dafa bhejta hai."""
    s1 = Snapshot("running", (), (ev(1), ev(2)))
    s2 = Snapshot("running", (), (ev(1), ev(2), ev(3)))
    done = Snapshot("completed", (), (ev(1), ev(2), ev(3)))
    out, _ = run(collect([s1, s2, done]))
    ids = [i for k, i, _ in parse(out) if k == "task_event"]
    assert ids == ["1", "2", "3"]


def test_late_committed_lower_id_is_delivered():
    """id 5 id 6 ke baad commit hui: cursor 6 par hai magar 5 phir bhi aani chahiye (at-least-once, gum nahi)."""
    s1 = Snapshot("running", (), (ev(6),))
    s2 = Snapshot("running", (), (ev(5), ev(6)))
    done = Snapshot("completed", (), (ev(5), ev(6)))
    out, calls = run(collect([s1, s2, done]))
    ids = [i for k, i, _ in parse(out) if k == "task_event"]
    assert ids == ["6", "5"]
    assert calls[:3] == [0, 6, 6]  # cursor sirf aage barhta hai


def test_events_in_one_batch_are_emitted_in_id_order():
    s = Snapshot("completed", (), (ev(9), ev(3), ev(7)))  # SQL ka order: nayi pehle, window wali baad mein
    out, _ = run(collect([s]))
    assert [i for k, i, _ in parse(out) if k == "task_event"] == ["3", "7", "9"]


def test_cursor_starts_at_after_and_never_moves_back():
    out, calls = run(collect([Snapshot("running", (), (ev(10),)), Snapshot("completed", (), (ev(4),))], after=9))
    assert calls[0] == 9 and calls[1] == 10


def test_stream_does_one_more_round_after_terminal_to_flush_final_events():
    """Status 'completed' ke saath hi aakhri event (jaise 'Task completed.') baad ke poll mein aa sakta hai."""
    s1 = Snapshot("completed", (), (ev(1),))
    s2 = Snapshot("completed", (), (ev(1), ev(2, "Task completed.")))
    out, calls = run(collect([s1, s2]))
    msgs = parse(out)
    assert [m[2].get("message") for m in msgs if m[0] == "task_event"] == ["m", "Task completed."]
    assert msgs[-1][0] == "end" and len(calls) == 2


def test_heartbeat_sent_when_quiet_but_not_when_active():
    quiet = Snapshot("running", (("s1", "running"),))
    out, _ = run(collect([quiet], heartbeat=5.0, poll=1.0, max_seconds=12.0))
    assert out.count(sse_comment()) >= 1
    # har poll par naya event aaye to heartbeat ki zaroorat nahi
    busy = [Snapshot("running", (), tuple(ev(i) for i in range(1, k + 1))) for k in range(1, 12)]
    out2, _ = run(collect(busy, heartbeat=5.0, poll=1.0, max_seconds=10.0))
    assert sse_comment() not in out2


def test_stream_asks_client_to_reconnect_after_max_seconds():
    out, calls = run(collect([Snapshot("running", (("s1", "running"),))], max_seconds=5.0, poll=1.0))
    assert parse(out)[-1][0] == "reconnect"
    assert len(calls) <= 7  # hamesha nahi chalti


def test_missing_task_ends_stream():
    out, _ = run(collect([None]))
    assert parse(out) == [("end", None, {"status": "missing"})]


def test_database_error_closes_stream_cleanly_without_leaking_details():
    out, _ = run(collect([RuntimeError("password=hunter2 host=db")]))
    msgs = parse(out)
    assert msgs == [("error", None, {"code": "STREAM_ERROR"})]
    assert "hunter2" not in "".join(out)


def test_cancellation_is_not_swallowed():
    """Client chala jaye to server task cancel hota hai: generator use dabana nahi chahiye."""
    async def go():
        async def fetch(cursor):
            raise asyncio.CancelledError()

        gen = stream_task(fetch, sleep=asyncio.sleep)
        await gen.__anext__()  # retry line
        with pytest.raises(asyncio.CancelledError):
            await gen.__anext__()

    run(go())


# ---- limiter ----------------------------------------------------------------------------------------------------------
def test_limiter_caps_per_user_and_isolates_users():
    lim, a, b = StreamLimiter(2), uuid.uuid4(), uuid.uuid4()
    assert lim.try_acquire(a) and lim.try_acquire(a)
    assert not lim.try_acquire(a)
    assert lim.try_acquire(b)  # doosre user par asar nahi
    lim.release(a)
    assert lim.try_acquire(a)
    assert lim.active(a) == 2


def test_lease_release_is_idempotent():
    lim, u = StreamLimiter(1), uuid.uuid4()
    lease = lim.lease(u)
    assert lease is not None and lim.lease(u) is None
    lease.release()
    lease.release()  # generator finally + background task dono: ek hi dafa ginti ghate
    again = lim.lease(u)
    assert again is not None and lim.lease(u) is None  # double release se hadd barh nahi gayi


def test_double_release_does_not_free_another_streams_slot():
    lim, u = StreamLimiter(2), uuid.uuid4()
    first, second = lim.lease(u), lim.lease(u)
    assert first is not None and second is not None
    first.release()
    first.release()  # dobara: doosri stream ki jagah nahi khuni chahiye
    assert lim.active(u) == 1
    second.release()
    assert lim.active(u) == 0


def test_limiter_rejects_nonsense_limit_and_underflow():
    with pytest.raises(ValueError):
        StreamLimiter(0)
    lim, u = StreamLimiter(1), uuid.uuid4()
    lim.release(u)  # kabhi acquire na hua: ginti manfi nahi hoti
    assert lim.active(u) == 0 and lim.try_acquire(u)
