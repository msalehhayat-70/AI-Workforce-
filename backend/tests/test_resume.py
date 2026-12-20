"""Resume (Day 16): crash ke baad ya retry par complete steps dobara nahi chalte. Database ke baghair."""
import json
from types import SimpleNamespace

import pytest

from app.graph.executor import run_plan
from app.graph.resume import ResumePoint, build_resume
from app.graph.runner import StepFailed
from app.manager.handler import make_manager_handler
from app.manager.plan import Plan
from app.manager.rules import rule_based_plan
from app.worker.runner import Claim, TaskAborted
from tests.test_graph_executor import Func, Sink, plan, step
from tests.test_manager_handler import RulesPlanner, Store
from tests.test_worker_runner import FakeQueue, claim, kinds, worker

P3 = plan(step("s1"), step("s2", ["s1"], "content"), step("s3", ["s1"], "seo"))
OUT1 = {"simulated": False, "summary": "found"}


def rows(**states):
    return [(k, v if isinstance(v, str) else v[0], None if isinstance(v, str) else v[1]) for k, v in states.items()]


# ---- build_resume (pure) -----------------------------------------------------------------------------------------------------
def test_no_plan_means_plan_from_scratch():
    assert build_resume(None, rows(s1="pending")) is None
    assert build_resume("", []) is None
    assert build_resume({}, []) is None


def test_corrupt_or_invalid_plan_is_not_resumed():
    assert build_resume("{not json", []) is None
    assert build_resume({"goal": "x"}, []) is None
    bad = json.loads(P3.model_dump_json())
    bad["steps"][1]["depends_on"] = ["s9"]  # kharab reference
    assert build_resume(bad, rows(s1="pending", s2="pending", s3="pending")) is None
    cyc = json.loads(P3.model_dump_json())
    cyc["steps"][0]["depends_on"] = ["s2"]
    assert build_resume(cyc, rows(s1="pending", s2="pending", s3="pending")) is None


def test_steps_must_match_the_plan_exactly():
    pj = P3.model_dump_json()
    assert build_resume(pj, rows(s1="pending", s2="pending")) is None  # ek step kam
    assert build_resume(pj, rows(s1="pending", s2="pending", s3="pending", s4="pending")) is None  # ek zyada
    assert build_resume(pj, rows(s1="pending", s2="pending", s9="pending")) is None  # alag key
    dup = rows(s1="pending", s2="pending", s3="pending") + [("s1", "pending", None)]
    assert build_resume(pj, dup) is None


def test_completed_kept_and_others_reset():
    pt = build_resume(P3.model_dump_json(), rows(s1=("completed", OUT1), s2="running", s3="skipped"))
    assert isinstance(pt, ResumePoint)
    assert pt.done == {"s1": OUT1} and pt.reset == ["s2", "s3"] and [s.id for s in pt.plan.steps] == ["s1", "s2", "s3"]


def test_failed_step_is_reset_and_pending_is_not():
    pt = build_resume(P3.model_dump_json(), rows(s1=("completed", OUT1), s2="failed", s3="pending"))
    assert pt.done == {"s1": OUT1} and pt.reset == ["s2"]  # pending ko reset ki zaroorat nahi


def test_completed_without_output_is_rerun_not_trusted():
    pt = build_resume(P3.model_dump_json(), rows(s1=("completed", None), s2="pending", s3="pending"))
    assert pt.done == {} and pt.reset == ["s1"]
    pt = build_resume(P3.model_dump_json(), rows(s1=("completed", "junk"), s2="pending", s3="pending"))
    assert pt.done == {}


def test_everything_done_resumes_to_nothing_left():
    pt = build_resume(P3.model_dump_json(), rows(s1=("completed", OUT1), s2=("completed", {"x": 1}), s3=("completed", {"y": 2})))
    assert len(pt.done) == 3 and pt.reset == []


def test_plan_may_come_as_dict_or_json_text():
    assert build_resume(json.loads(P3.model_dump_json()), rows(s1="pending", s2="pending", s3="pending")) is not None


# ---- executor with done -----------------------------------------------------------------------------------------------------
def test_done_steps_are_not_run_again_and_feed_their_dependents():
    sink, r = Sink(), Func(lambda s, i: {"ran": s.id, "got": sorted(i)})
    summary = run_plan(P3, r, sink, done={"s1": OUT1})
    assert sorted(c[0] for c in r.calls) == ["s2", "s3"]
    assert sink.kinds("started") == ["s2", "s3"] or sorted(sink.kinds("started")) == ["s2", "s3"]
    assert all(c[1] == {"s1": OUT1} for c in r.calls)  # dependents ko purana output mila
    assert (summary.completed, summary.resumed, summary.failed) == (3, 1, 0)


def test_all_done_runs_nothing():
    sink, r = Sink(), Func(lambda s, i: {})
    summary = run_plan(P3, r, sink, done={"s1": OUT1, "s2": {"a": 1}, "s3": {"b": 2}})
    assert r.calls == [] and sink.log == [] and summary.completed == 3 and summary.resumed == 3


def test_done_with_unknown_step_is_ignored():
    r = Func(lambda s, i: {})
    summary = run_plan(P3, r, Sink(), done={"zzz": {"a": 1}})
    assert summary.resumed == 0 and summary.completed == 3 and len(r.calls) == 3


def test_resumed_simulated_and_needs_review_still_counted_for_the_result():
    summary = run_plan(P3, Func(lambda s, i: {"simulated": False}), Sink(), done={"s1": {"simulated": True}, "s3": {"needs_review": True}})
    assert summary.simulated == 1 and summary.needs_review == 1 and summary.resumed == 2


def test_failure_after_resume_still_skips_only_dependents():
    def fn(s, i):
        if s.id == "s2":
            raise StepFailed("nope")
        return {}

    p = plan(step("s1"), step("s2", ["s1"]), step("s3", ["s2"]), step("s4", ["s1"]))
    sink = Sink()
    summary = run_plan(p, Func(fn), sink, done={"s1": OUT1})
    assert sink.kinds("failed") == ["s2"] and sink.kinds("skipped") == ["s3"] and summary.completed == 2


# ---- handler -----------------------------------------------------------------------------------------------------------------
class Resume:
    def __init__(self, point=None, exc=None):
        self.point, self.exc, self.loaded = point, exc, []

    def load(self, c):
        self.loaded.append(c.id)
        if self.exc:
            raise self.exc
        return self.point


class Planner:
    def __init__(self):
        self.calls = 0

    def plan(self, request, *, task_id):
        self.calls += 1
        return rule_based_plan(request)


def run_handler(resume, planner=None, runner=None, store=None):
    q = FakeQueue([claim()])
    planner, store = planner or Planner(), store or Store()
    runner = runner or Func(lambda s, i: {"simulated": False})
    h = make_manager_handler(planner, store, runner, lambda c: Sink(), resume=resume)
    worker(q, h).run_once()
    return q, planner, store, runner


def test_resume_skips_planning_and_saving_and_keeps_done_steps():
    point = ResumePoint(P3, {"s1": OUT1}, ["s2"])
    q, planner, store, runner = run_handler(Resume(point))
    assert planner.calls == 0 and store.saved == []  # nayi plan nahi, purane steps rows delete nahi
    assert sorted(c[0] for c in runner.calls) == ["s2", "s3"]
    kind, result = q.log[-1]
    assert kind == "complete" and result["resumed_steps"] == 1 and "finished earlier" in result["message"]
    assert [e[1] for e in q.log if e[0] == "beat"][-3:] == ["Reading the request", "Resuming the plan", "Running the plan"]


def test_no_resume_point_plans_normally():
    q, planner, store, runner = run_handler(Resume(None))
    assert planner.calls == 1 and len(store.saved) == 1 and "resumed_steps" not in q.log[-1][1]


def test_without_a_resume_store_nothing_changes():
    q, planner, store, _ = run_handler(None)
    assert planner.calls == 1 and len(store.saved) == 1


def test_lost_task_during_resume_load_stops_quietly():
    q, planner, store, runner = run_handler(Resume(exc=TaskAborted("x")))
    assert "complete" not in kinds(q) and "fail" not in kinds(q) and planner.calls == 0 and runner.calls == []


def test_all_steps_already_done_completes_without_running_anything():
    point = ResumePoint(P3, {"s1": OUT1, "s2": {"simulated": False}, "s3": {"simulated": False}}, [])
    q, _, _, runner = run_handler(Resume(point))
    kind, result = q.log[-1]
    assert kind == "complete" and runner.calls == [] and result["resumed_steps"] == 3 and result["demo"] is False


def test_step_failure_after_resume_fails_the_task_with_the_usual_message():
    def boom(s, i):
        raise StepFailed("x")

    q, *_ = run_handler(Resume(ResumePoint(P3, {"s1": OUT1}, ["s2"])), runner=Func(boom))
    assert kinds(q)[-1] == "fail" and "failed" in q.log[-1][1]


# ---- worker attempts (attempt_base) -----------------------------------------------------------------------------------------------
def test_claim_tries_defaults_to_attempt_and_uses_run_attempt_when_given():
    assert Claim(id="t", user_id="u", title="T", request="r", attempt=5).tries == 5
    assert Claim(id="t", user_id="u", title="T", request="r", attempt=5, run_attempt=1).tries == 1
    assert Claim(id="t", user_id="u", title="T", request="r", attempt=5, run_attempt=0).tries == 0


def test_retried_task_gets_a_fresh_round_of_attempts():
    c = Claim(id="t1", user_id="u1", title="T", request="Write a blog post about solar panels", attempt=4, run_attempt=1)  # chauthi lifetime attempt, round ki pehli
    q = FakeQueue([c])
    worker(q, lambda cl, x: 1 / 0, max_attempts=3).run_once()
    assert kinds(q)[-1] == "requeue"  # run_attempt 1 < 3: dobara koshish
    c2 = Claim(id="t1", user_id="u1", title="T", request="r" * 12, attempt=6, run_attempt=3)
    q2 = FakeQueue([c2])
    worker(q2, lambda cl, x: 1 / 0, max_attempts=3).run_once()
    assert kinds(q2)[-1] == "fail"


def test_old_style_claim_without_run_attempt_still_behaves():
    q = FakeQueue([claim(attempt=3)])
    worker(q, lambda cl, x: 1 / 0, max_attempts=3).run_once()
    assert kinds(q)[-1] == "fail"
