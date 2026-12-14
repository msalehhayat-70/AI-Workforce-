"""Graph executor ke tests: asal threads, database ke baghair (fake sink)."""
import threading
import time

import pytest

from app.graph.executor import run_plan
from app.graph.runner import SimulatedRunner, StepFailed
from app.graph.state import SharedState
from app.manager.plan import Plan, PlanStep
from app.worker.runner import TaskAborted


def step(i, deps=(), agent="research"):
    return PlanStep(id=i, agent=agent, instruction=f"Instruction for step {i}", depends_on=list(deps), expected_output="out")


def plan(*steps):
    return Plan(goal="A test goal", deliverable="d", success_criteria=["c"], steps=list(steps))


class Sink:
    """Nakli database: record karta hai ke kya hua; `refuse_*` se fenced-out (task ab hamara nahi) simulate hota hai."""

    def __init__(self, refuse_start=None, refuse_finish=None):
        self.log = []
        self.refuse_start, self.refuse_finish = refuse_start, refuse_finish
        self._lock = threading.Lock()

    def _add(self, *e):
        with self._lock:
            self.log.append(e)

    def started(self, s):
        self._add("started", s.id)
        return s.id != self.refuse_start

    def finished(self, s, out):
        self._add("finished", s.id)
        return s.id != self.refuse_finish

    def failed(self, s, err):
        self._add("failed", s.id, err)
        return True

    def skipped(self, s, reason):
        self._add("skipped", s.id)
        return True

    def kinds(self, kind):
        return [e[1] for e in self.log if e[0] == kind]


class Func:
    def __init__(self, fn):
        self.fn = fn
        self.calls = []

    def run(self, s, inputs):
        self.calls.append((s.id, inputs))
        return self.fn(s, inputs)


def ok(s, inputs):
    return {"v": s.id}


# ---- parallel
def test_independent_steps_really_run_at_the_same_time():
    barrier = threading.Barrier(2, timeout=3)  # dono steps ek saath andar ho'n warna BrokenBarrierError

    def fn(s, inputs):
        barrier.wait()
        return {"v": s.id}

    summary = run_plan(plan(step("s1"), step("s2")), Func(fn), Sink(), max_parallel=3)
    assert (summary.completed, summary.failed, summary.skipped) == (2, 0, 0) and summary.max_concurrent == 2


def test_sequential_steps_never_overlap():
    active, peak, lock = 0, 0, threading.Lock()

    def fn(s, inputs):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.02)
        with lock:
            active -= 1
        return {}

    s = run_plan(plan(step("s1"), step("s2", ["s1"]), step("s3", ["s2"])), Func(fn), Sink())
    assert peak == 1 and s.completed == 3 and s.max_concurrent == 1


def test_max_parallel_is_respected():
    active, peak, lock = 0, 0, threading.Lock()

    def fn(s, inputs):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with lock:
            active -= 1
        return {}

    p = plan(*[step(f"s{i}") for i in range(1, 6)])
    s = run_plan(p, Func(fn), Sink(), max_parallel=2)
    assert peak == 2 and s.max_concurrent == 2 and s.completed == 5


def test_step_starts_as_soon_as_its_own_dependencies_finish():
    # s2 jaldi khatam hota hai; s3 (s2 par depend) ko s1 (lamba) ka intezar nahi karna chahiye
    s3_started_before_s1_done = threading.Event()
    s1_done = threading.Event()

    def fn(s, inputs):
        if s.id == "s1":
            time.sleep(0.4)
            s1_done.set()
        if s.id == "s3" and not s1_done.is_set():
            s3_started_before_s1_done.set()
        return {}

    run_plan(plan(step("s1"), step("s2"), step("s3", ["s2"])), Func(fn), Sink(), max_parallel=3)
    assert s3_started_before_s1_done.is_set()


# ---- data flow
def test_step_gets_only_its_dependencies_outputs():
    r = Func(lambda s, i: {"from": s.id})
    run_plan(plan(step("s1"), step("s2"), step("s3", ["s1"])), r, Sink(), max_parallel=1)
    seen = dict(r.calls)
    assert seen["s3"] == {"s1": {"from": "s1"}} and seen["s1"] == {} and seen["s2"] == {}


def test_parallel_outputs_do_not_overwrite_each_other():
    r = Func(lambda s, i: {"from": s.id})
    run_plan(plan(step("s1"), step("s2"), step("s3", ["s1", "s2"])), r, Sink())
    assert dict(r.calls)["s3"] == {"s1": {"from": "s1"}, "s2": {"from": "s2"}}


# ---- failure handling
def test_failure_skips_dependents_but_independent_branches_finish():
    def fn(s, inputs):
        if s.id == "s1":
            raise StepFailed("could not research")
        return {}

    sink = Sink()
    p = plan(step("s1"), step("s2", ["s1"]), step("s3", ["s2"]), step("s4"))
    s = run_plan(p, Func(fn), sink)
    assert (s.completed, s.failed, s.skipped) == (1, 1, 2)
    assert sink.kinds("failed") == ["s1"] and sorted(sink.kinds("skipped")) == ["s2", "s3"]
    assert "s4" in sink.kinds("finished") and "s2" not in sink.kinds("started")


def test_unexpected_exception_is_hidden_from_the_user():
    def fn(s, inputs):
        raise ValueError("secret db password is hunter2")

    sink = Sink()
    run_plan(plan(step("s1")), Func(fn), sink)
    err = [e for e in sink.log if e[0] == "failed"][0][2]
    assert err == "The step failed." and "hunter2" not in err


def test_step_failed_message_is_passed_on():
    def fn(s, inputs):
        raise StepFailed("No usable sources found.")

    sink = Sink()
    run_plan(plan(step("s1")), Func(fn), sink)
    assert [e for e in sink.log if e[0] == "failed"][0][2] == "No usable sources found."


def test_one_failure_does_not_stop_a_parallel_sibling():
    def fn(s, inputs):
        if s.id == "s1":
            raise StepFailed("x")
        return {}

    sink = Sink()
    s = run_plan(plan(step("s1"), step("s2")), Func(fn), sink)
    assert (s.completed, s.failed) == (1, 1) and "s2" in sink.kinds("finished")


# ---- cancel / fenced-out
def test_start_refused_aborts_and_runs_nothing_more():
    r = Func(ok)
    with pytest.raises(TaskAborted):
        run_plan(plan(step("s1"), step("s2", ["s1"])), r, Sink(refuse_start="s1"))
    assert r.calls == []


def test_finish_refused_aborts_and_does_not_start_dependents():
    r = Func(ok)
    sink = Sink(refuse_finish="s1")
    with pytest.raises(TaskAborted):
        run_plan(plan(step("s1"), step("s2", ["s1"])), r, sink)
    assert "s2" not in sink.kinds("started")


def test_lost_flag_stops_the_run_between_steps():
    lost = threading.Event()

    def fn(s, inputs):
        lost.set()  # pehla step chalte hue task cancel ho gaya
        return {}

    r = Func(fn)
    with pytest.raises(TaskAborted):
        run_plan(plan(step("s1"), step("s2", ["s1"])), r, Sink(), lost=lost)
    assert [c[0] for c in r.calls] == ["s1"]


def test_lost_flag_noticed_even_while_a_long_step_runs(monkeypatch):
    import app.graph.executor as ex

    monkeypatch.setattr(ex, "POLL_SECONDS", 0.05)
    lost, release = threading.Event(), threading.Event()
    threading.Timer(0.1, lost.set).start()

    def fn(s, inputs):
        release.wait(2)
        return {}

    t0 = time.time()
    with pytest.raises(TaskAborted):
        run_plan(plan(step("s1")), Func(fn), Sink(), lost=lost)
    release.set()
    assert time.time() - t0 < 2.5


# ---- misc
def test_summary_counts_and_empty_inputs_for_simulated_runner():
    r = SimulatedRunner(0, sleep=lambda s: None)
    out = r.run(step("s2", ["s1"], "seo"), {"s1": {}})
    assert out == {"simulated": True, "agent": "seo", "used_inputs": ["s1"]}


def test_shared_state_blocked_and_ready():
    st = SharedState()
    s2 = step("s2", ["s1"])
    assert not st.ready(s2) and not st.blocked(s2)
    st.fail("s1")
    assert st.blocked(s2) and not st.ready(s2)
    st2 = SharedState()
    st2.complete("s1", {"a": 1})
    assert st2.ready(s2) and st2.inputs_for(s2) == {"s1": {"a": 1}}


def test_max_parallel_below_one_still_runs_one_at_a_time():
    s = run_plan(plan(step("s1"), step("s2")), Func(ok), Sink(), max_parallel=0)
    assert s.completed == 2 and s.max_concurrent == 1
