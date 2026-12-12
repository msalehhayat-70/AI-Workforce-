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
