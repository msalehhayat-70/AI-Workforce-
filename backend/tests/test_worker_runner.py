"""Worker ke dimagh (runner.py) ke tests. Fake in-memory queue use hoti hai, is liye database ki zaroorat nahi."""
import threading

import pytest

from app.worker.handlers import DEMO_STEPS, make_demo_handler
from app.worker.runner import Claim, TaskAborted, Worker


class FakeQueue:
    """Queue ka sada nakli version: ek task, aur ye record ke kya kya hua."""

    def __init__(self, claims=(), exhausted=(), lose_after=None):
        self.pending = list(claims)
        self.exhausted = list(exhausted)
        self.lose_after = lose_after  # itne heartbeats ke baad lease "kho" do (cancel/doosra worker)
        self.log: list[tuple] = []
        self.beats = 0
        self.running_ok = True

    def fail_exhausted(self):
        out, self.exhausted = self.exhausted, []
        return out

    def claim_next(self):
        return self.pending.pop(0) if self.pending else None

    def mark_running(self, claim):
        self.log.append(("running", claim.id))
        return self.running_ok

    def heartbeat(self, claim, message=None):
        self.beats += 1
        self.log.append(("beat", message))
        return not (self.lose_after is not None and self.beats > self.lose_after)

    def complete(self, claim, result):
        self.log.append(("complete", result))
        return True

    def requeue(self, claim, reason):
        self.log.append(("requeue", reason))
        return True

    def fail(self, claim, error):
        self.log.append(("fail", error))
        return True


def claim(attempt=1, request="Write a blog post about solar panels"):
    return Claim(id="t1", user_id="u1", title="T", request=request, attempt=attempt)


def worker(q, handler, max_attempts=3):
    return Worker(q, handler, max_attempts=max_attempts, poll_seconds=0.01)


def kinds(q):
    return [e[0] for e in q.log]


def test_empty_queue_returns_false():
    assert worker(FakeQueue(), lambda c, x: {}).run_once() is False


def test_success_path_completes_with_handler_result():
    q = FakeQueue([claim()])
    assert worker(q, lambda c, x: {"ok": True}).run_once() is True
    assert kinds(q) == ["running", "complete"] and q.log[-1][1] == {"ok": True}


def test_handler_error_requeues_while_attempts_remain():
    q = FakeQueue([claim(attempt=1)])

    def boom(c, x):
        raise ValueError("secret internal detail")

    assert worker(q, boom, max_attempts=3).run_once() is True
    assert q.log[-1] == ("requeue", "ValueError")


def test_handler_error_fails_task_after_last_attempt_without_leaking_details():
    q = FakeQueue([claim(attempt=3)])

    def boom(c, x):
        raise ValueError("secret internal detail")

    worker(q, boom, max_attempts=3).run_once()
    assert q.log[-1][0] == "fail" and "secret" not in q.log[-1][1]


def test_lost_lease_stops_handler_and_writes_nothing_more():
    q = FakeQueue([claim()], lose_after=1)
    reached_end = []

    def handler(c, ctx):
        ctx.checkpoint("one")
        ctx.checkpoint("two")  # yahan lease chali jati hai -> TaskAborted
        reached_end.append(True)
        return {"x": 1}

    assert worker(q, handler).run_once() is True
    assert not reached_end and kinds(q) == ["running", "beat", "beat"]  # na complete, na requeue, na fail


def test_task_cancelled_before_start_is_skipped():
    q = FakeQueue([claim()])
    q.running_ok = False
    called = []
    assert worker(q, lambda c, x: called.append(1) or {}).run_once() is True
    assert not called and kinds(q) == ["running"]


def test_exhausted_tasks_are_reported_each_poll(caplog):
    q = FakeQueue(exhausted=["dead-1"])
    with caplog.at_level("WARNING", logger="aiw.worker"):
        worker(q, lambda c, x: {}).run_once()
    assert any("failed after worker stopped" in r.message for r in caplog.records)


def test_worker_loop_survives_queue_errors_and_stops_on_event():
    stop = threading.Event()
    calls = {"n": 0}

    class Flaky(FakeQueue):
        def claim_next(self):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("database down")
            if calls["n"] >= 3:
                stop.set()
            return None

    worker(Flaky(), lambda c, x: {}).run_forever(stop)
    assert calls["n"] >= 3  # error ke baad bhi chalta raha, aur stop par nikal gaya


def test_worker_loop_processes_all_tasks_before_waiting():
    stop = threading.Event()
    q = FakeQueue([claim(), claim()])
    seen = []

    def handler(c, x):
        seen.append(c.id)
        if len(seen) == 2:
            stop.set()
        return {}

    worker(q, handler).run_forever(stop)
    assert seen == ["t1", "t1"]


def test_demo_handler_checkpoints_every_step_and_marks_result_as_demo():
    q = FakeQueue([claim()])
    sleeps = []
    w = worker(q, make_demo_handler(0.5, sleep=sleeps.append))
    w.run_once()
    beats = [e[1] for e in q.log if e[0] == "beat"]
    assert beats == list(DEMO_STEPS) and sleeps == [0.5] * len(DEMO_STEPS)
    result = q.log[-1][1]
    assert result["demo"] is True and "simulated" in result["message"].lower()
    assert result["request_characters"] == len("Write a blog post about solar panels")


def test_task_aborted_is_not_swallowed_as_a_normal_error():
    q = FakeQueue([claim()])

    def handler(c, ctx):
        raise TaskAborted("t1")

    worker(q, handler).run_once()
    assert kinds(q) == ["running"]  # requeue/fail nahi hua
