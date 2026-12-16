"""Manager handler ke tests: worker + handler + fake store, database ki zaroorat nahi."""
from decimal import Decimal

from app.llm.errors import BudgetExceeded, LLMError
from app.manager.handler import make_manager_handler
from app.manager.planner import PlanError
from app.manager.rules import rule_based_plan
from tests.test_worker_runner import FakeQueue, claim, kinds, worker


class Store:
    def __init__(self, ok=True):
        self.ok = ok
        self.saved = []

    def save(self, c, plan):
        self.saved.append((c.id, plan))
        return self.ok


class RulesPlanner:
    def plan(self, request, *, task_id):
        return rule_based_plan(request)


class Boom:
    def __init__(self, exc):
        self.exc = exc

    def plan(self, request, *, task_id):
        raise self.exc


def test_plan_is_saved_and_task_completes_honestly():
    q, s = FakeQueue([claim()]), Store()
    worker(q, make_manager_handler(RulesPlanner(), s)).run_once()
    assert len(s.saved) == 1 and s.saved[0][0] == "t1"
    kind, result = q.log[-1]
    assert kind == "complete" and result["demo"] is True and result["steps"] == len(s.saved[0][1].steps)
    assert "not executed" in result["message"] and result["plan_source"] == "rules"


def test_checkpoints_report_progress():
    q = FakeQueue([claim()])
    worker(q, make_manager_handler(RulesPlanner(), Store())).run_once()
    assert [e[1] for e in q.log if e[0] == "beat"] == ["Reading the request", "Planning the work", "Saving the plan"]


def test_plan_error_fails_permanently_with_safe_message():
    q = FakeQueue([claim()])
    worker(q, make_manager_handler(Boom(PlanError("secret internal detail")), Store())).run_once()
    assert kinds(q)[-1] == "fail" and "requeue" not in kinds(q)
    assert "secret internal detail" not in q.log[-1][1] and "valid plan" in q.log[-1][1]


def test_budget_exceeded_fails_permanently():
    q = FakeQueue([claim()])
    worker(q, make_manager_handler(Boom(BudgetExceeded(Decimal("1"), Decimal("1"))), Store())).run_once()
    assert kinds(q)[-1] == "fail" and "requeue" not in kinds(q)


def test_transient_llm_error_is_retried():
    q = FakeQueue([claim()])
    worker(q, make_manager_handler(Boom(LLMError("temporary")), Store())).run_once()
    assert kinds(q)[-1] == "requeue"


def test_lost_task_does_not_complete():
    q, s = FakeQueue([claim()]), Store(ok=False)  # save wapas False: cancel/takeover
    worker(q, make_manager_handler(RulesPlanner(), s)).run_once()
    assert "complete" not in kinds(q) and "fail" not in kinds(q)


# ---- Day 10: plan ko graph ki tarah chalana
from app.graph.runner import SimulatedRunner, StepFailed  # noqa: E402
from tests.test_graph_executor import Sink  # noqa: E402


class Failing(SimulatedRunner):
    def __init__(self, bad):
        super().__init__(0, sleep=lambda s: None)
        self.bad = bad

    def run(self, step, inputs):
        if step.agent == self.bad:
            raise StepFailed("boom")
        return super().run(step, inputs)


def _run(request, runner, sink=None, store=None, planner=None):
    sink = sink or Sink()
    q = FakeQueue([claim(request=request)])
    h = make_manager_handler(planner or RulesPlanner(), store or Store(), runner, lambda c: sink, max_parallel=3)
    worker(q, h).run_once()
    return q, sink


def test_plan_is_executed_and_result_says_simulated():
    q, sink = _run("Research solar panels and analyse the prices, then write a post", SimulatedRunner(0, sleep=lambda s: None))
    kind, result = q.log[-1]
    assert kind == "complete" and result["demo"] is True
    assert "simulated" in result["message"] and "No real AI agents" in result["message"]
    assert result["simulated_steps"] == result["steps"] == len(sink.kinds("finished"))
    assert result["max_parallel_steps"] >= 2  # research aur data_analyst independent hain
    assert "Running the plan" in [e[1] for e in q.log if e[0] == "beat"]


def test_failed_step_fails_the_task_permanently_with_a_safe_message():
    q, sink = _run("Research solar panels then write a post", Failing("research"))
    assert kinds(q)[-1] == "fail" and "requeue" not in kinds(q) and "complete" not in kinds(q)
    assert q.log[-1][1] == "1 step failed and 1 could not run."
    assert sink.kinds("skipped")


def test_cancel_during_run_does_not_complete_the_task():
    q = FakeQueue([claim(request="Research solar panels then write a post")], lose_after=3)
    s = Sink(refuse_start="s2")  # doosra step shuru karte waqt task ab hamara nahi
    worker(q, make_manager_handler(RulesPlanner(), Store(), SimulatedRunner(0, sleep=lambda x: None), lambda c: s)).run_once()
    assert "complete" not in kinds(q) and "fail" not in kinds(q)


def test_without_a_runner_steps_are_not_executed():
    q = FakeQueue([claim()])
    worker(q, make_manager_handler(RulesPlanner(), Store())).run_once()
    assert "not executed" in q.log[-1][1]["message"] and "simulated_steps" not in q.log[-1][1]


# ---- Day 11: asli (research) aur simulated steps ka mila-jula result
class OutRunner:
    """Har step ka output `simulated` flag ke saath: research asli, baqi simulated."""

    def run(self, step, inputs):
        return {"simulated": step.agent != "research", "agent": step.agent}


def test_mixed_real_and_simulated_steps_are_reported_honestly():
    q = FakeQueue([claim(request="Research solar panels then write a post")])
    worker(q, make_manager_handler(RulesPlanner(), Store(), None, lambda c: Sink(), runner_factory=lambda c, p: OutRunner())).run_once()
    kind, result = q.log[-1]
    assert kind == "complete" and result["demo"] is True
    assert result["real_steps"] == 1 and result["simulated_steps"] == 1
    assert result["message"] == "Plan created. 1 step ran for real; 1 was simulated because those agents are not connected yet."


def test_all_real_steps_is_not_a_demo_result():
    class Real:
        def run(self, step, inputs):
            return {"simulated": False}

    q = FakeQueue([claim(request="Research solar panels then write a post")])
    worker(q, make_manager_handler(RulesPlanner(), Store(), None, lambda c: Sink(), runner_factory=lambda c, p: Real())).run_once()
    result = q.log[-1][1]
    assert result["demo"] is False and result["real_steps"] == 2 and result["message"] == "Plan created and all 2 steps ran."


def test_runner_factory_gets_the_claim_so_agents_know_their_task():
    seen = []
    q = FakeQueue([claim()])

    def factory(c, p):
        seen.append((c.id, len(p.steps) > 0))
        return OutRunner()

    worker(q, make_manager_handler(RulesPlanner(), Store(), None, lambda c: Sink(), runner_factory=factory)).run_once()
    assert seen == [("t1", True)]
