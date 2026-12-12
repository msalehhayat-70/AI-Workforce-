"""Planner ke tests: offline rules aur LLM planner (nakli provider, repair loop)."""
import json
from decimal import Decimal

import pytest

from app.llm.errors import BudgetExceeded
from app.llm.gateway import LLMGateway
from app.llm.pricing import PriceTable
from app.llm.providers.fake import FakeProvider
from app.manager.catalogue import AGENTS, MAX_STEPS
from app.manager.plan import execution_levels, validate_plan
from app.manager.planner import SYSTEM, Planner, PlanError
from app.manager.rules import rule_based_plan


class Store:
    def __init__(self, budget="1"):
        self.budget, self.records = Decimal(budget), []

    def budget_and_spent(self, t):
        return self.budget, Decimal(0)

    def record(self, u):
        self.records.append(u)


class Scripted(FakeProvider):
    name = "scripted"  # "fake" se alag, taake planner LLM raaste par jaye


def planner(script, **kw):
    p = Scripted(script)
    return Planner(LLMGateway(p, Store(), PriceTable(), default_model="fake-1", sleep=lambda s: None), **kw), p


GOOD = json.dumps({
    "goal": "Competitor pricing report", "deliverable": "A report", "success_criteria": ["Covers 3 competitors"],
    "steps": [
        {"id": "s1", "agent": "research", "instruction": "Find three competitors and their prices", "depends_on": []},
        {"id": "s2", "agent": "content", "instruction": "Write the report from the findings", "depends_on": ["s1"]},
    ],
})
CYCLE = GOOD.replace('"depends_on": []', '"depends_on": ["s2"]')
UNKNOWN = GOOD.replace('"research"', '"wizard"')


# ---- offline rules planner ----
@pytest.mark.parametrize(
    "request_text,expected",
    [
        ("Research the top three competitors and summarise their pricing", {"research", "content"}),
        ("Analyse this CSV of monthly sales and make a chart", {"data_analyst"}),
        ("Do an SEO audit and suggest keywords for my homepage", {"seo"}),
        ("Fix the bug in my python script", {"developer"}),
        ("Write a blog post about solar panels", {"content"}),
        ("Hello there, please help me with something vague", {"research", "content"}),
    ],
)
def test_rules_planner_picks_sensible_agents(request_text, expected):
    agents = {s.agent for s in rule_based_plan(request_text).steps}
    assert expected <= agents


def test_rules_planner_wires_dependencies_so_content_waits_for_findings():
    p = rule_based_plan("Research competitors, analyse the sales data, check SEO keywords and write a report")
    by = {s.agent: s for s in p.steps}
    assert set(by["content"].depends_on) == {by["research"].id, by["data_analyst"].id, by["seo"].id}
    assert by["seo"].depends_on == [by["research"].id] and by["research"].depends_on == []
    levels = execution_levels(p)
    assert by["research"].id in levels[0] and by["data_analyst"].id in levels[0]  # parallel


def test_rules_planner_always_produces_a_valid_plan_for_any_text():
    samples = ["", "   ", "x", "!!!", "ردو میں کام", "write " * 400, "SEO keyword code csv research write bug data", "a\nb\tc", "'; DROP TABLE tasks;--"]
    words = ["research", "csv", "seo", "write", "code", "market", "email", "bug", "chart", "random"]
    samples += [" ".join(words[i::k]) for k in range(1, 8) for i in range(k)]
    for text in samples:
        p = rule_based_plan(text or "Do something useful")
        assert validate_plan(p) == [] and 1 <= len(p.steps) <= MAX_STEPS and p.source == "rules"
        assert {s.agent for s in p.steps} <= set(AGENTS)


def test_rules_plan_is_deterministic_and_keeps_long_requests_short():
    a, b = rule_based_plan("Write " + "x" * 3000), rule_based_plan("Write " + "x" * 3000)
    assert a == b and len(a.goal) <= 120 and all(len(s.instruction) <= 1000 for s in a.steps)


def test_fake_provider_uses_rules_and_makes_no_llm_call_and_no_cost():
    store = Store()
    fake = FakeProvider()
    pl = Planner(LLMGateway(fake, store, PriceTable(), default_model="fake-1"))
    plan = pl.plan("Research competitors and write a summary", task_id="t")
    assert plan.source == "rules" and fake.calls == [] and store.records == []


# ---- LLM planner ----
def test_llm_plan_valid_first_time_is_marked_with_model_and_prompt_is_safe():
    pl, prov = planner([GOOD])
    plan = pl.plan("Compare competitor pricing", task_id="t1")
    assert plan.source == "llm:fake-1" and len(plan.steps) == 2 and len(prov.calls) == 1
    req = prov.calls[0][0]
    assert req.system == SYSTEM and all(a in SYSTEM for a in AGENTS) and "QA agent always checks" in SYSTEM
    assert "<task>\nCompare competitor pricing\n</task>" in req.messages[0].content  # user text data ki tarah band


def test_invalid_plan_is_sent_back_with_the_errors_and_repaired():
    pl, prov = planner([CYCLE, UNKNOWN, GOOD], max_repairs=2)
    plan = pl.plan("x" * 20, task_id="t")
    assert len(plan.steps) == 2 and len(prov.calls) == 3
    second = prov.calls[1][0].messages
    assert [m.role for m in second] == ["user", "assistant", "user"] and second[1].content == CYCLE
    assert "cycle" in second[2].content
    assert "unknown agent" in prov.calls[2][0].messages[-1].content


def test_gives_up_after_max_repairs_with_a_safe_user_message():
    pl, prov = planner([CYCLE] * 3, max_repairs=2)
    with pytest.raises(PlanError) as e:
        pl.plan("x" * 20, task_id="t")
    assert len(prov.calls) == 3 and "cycle" in str(e.value) and "cycle" not in e.value.user_message


def test_unparseable_answers_are_repaired_too():
    pl, prov = planner(["Sorry, I cannot do that", "```json\n" + GOOD + "\n```"])
    assert pl.plan("x" * 20, task_id="t").steps[0].agent == "research" and len(prov.calls) == 2


def test_planning_respects_the_budget_guard_and_never_calls_the_provider():
    prov = Scripted([GOOD])
    pl = Planner(LLMGateway(prov, Store(budget="0"), PriceTable(), default_model="fake-1"))
    with pytest.raises(BudgetExceeded):
        pl.plan("x" * 20, task_id="t")
    assert prov.calls == []


def test_each_llm_attempt_is_a_logged_usage_row():
    store = Store()
    prov = Scripted([CYCLE, GOOD])
    Planner(LLMGateway(prov, store, PriceTable(), default_model="fake-1")).plan("x" * 20, task_id="t9")
    assert len(store.records) == 2 and all(r.task_id == "t9" for r in store.records)
