"""Plan validation ke tests: cycle, unknown agent aur baqi hadd (roadmap Day 9 ka test criterion)."""
import json

import pytest

from app.manager.catalogue import AGENTS, MAX_STEPS
from app.manager.plan import Plan, PlanInvalid, PlanStep, execution_levels, parse_plan, validate_plan


def step(i, agent="research", deps=(), instruction="Do the work for this step"):
    return {"id": i, "agent": agent, "instruction": instruction, "depends_on": list(deps), "expected_output": "x"}


def plan_dict(steps, **kw):
    return {"goal": "Competitor report", "deliverable": "Report", "success_criteria": ["Is accurate"], "steps": steps, **kw}


def parse(d):
    return parse_plan(json.dumps(d))


def errors_of(steps):
    with pytest.raises(PlanInvalid) as e:
        parse(plan_dict(steps))
    return e.value.errors


def test_valid_plan_from_the_workflow_doc_example_is_accepted():
    p = parse(plan_dict([step("s1"), step("s2", "seo"), step("s3", "content", ["s1", "s2"])]))
    assert [s.id for s in p.steps] == ["s1", "s2", "s3"]


def test_unknown_agent_is_rejected_and_names_the_allowed_ones():
    (e,) = errors_of([step("s1", "wizard")])
    assert "unknown agent" in e and "wizard" in e and all(a in e for a in AGENTS)


@pytest.mark.parametrize("agent", ["qa", "manager"])
def test_qa_and_manager_cannot_be_planned_steps(agent):
    (e,) = errors_of([step("s1", agent)])
    assert "unknown agent" in e
    if agent == "qa":
        assert "QA runs automatically" in e


def test_direct_cycle_is_rejected():
    e = errors_of([step("s1", deps=["s2"]), step("s2", deps=["s1"])])
    assert any("cycle" in x for x in e)


def test_long_cycle_and_steps_hanging_off_it_are_reported():
    e = errors_of([step("s1", deps=["s3"]), step("s2", deps=["s1"]), step("s3", deps=["s2"]), step("s4", deps=["s3"]), step("s5")])
    (msg,) = [x for x in e if "cycle" in x]
    assert all(i in msg for i in ("s1", "s2", "s3")) and "s5" not in msg


def test_self_dependency_is_rejected():
    assert any("depends on itself" in x for x in errors_of([step("s1", deps=["s1"])]))


def test_dependency_on_unknown_step_is_rejected():
    assert any('unknown step "s9"' in x for x in errors_of([step("s1", deps=["s9"])]))


def test_duplicate_ids_and_duplicate_dependencies_are_rejected():
    assert any("more than once" in x for x in errors_of([step("s1"), step("s1")]))
    assert any("same dependency twice" in x for x in errors_of([step("s1"), step("s2", deps=["s1", "s1"])]))


@pytest.mark.parametrize("bad", ["S1", "1s", "s 1", "s-1", "", "x" * 21])
def test_bad_step_ids_rejected(bad):
    with pytest.raises(PlanInvalid):
        parse(plan_dict([step(bad)]))


def test_max_steps_enforced():
    ok = [step(f"s{i}") for i in range(1, MAX_STEPS + 1)]
    assert len(parse(plan_dict(ok)).steps) == MAX_STEPS
    e = errors_of(ok + [step("s9")])
    assert any("too many steps" in x for x in e)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(steps=[]),
        lambda d: d.update(success_criteria=[]),
        lambda d: d.update(success_criteria=["a"] * 6),
        lambda d: d.update(success_criteria=["  "]),
        lambda d: d.update(goal="ab"),
        lambda d: d["steps"][0].update(instruction="short"),
        lambda d: d["steps"][0].update(instruction="x" * 1001),
        lambda d: d["steps"][0].update(depends_on="s1"),
        lambda d: d.pop("goal"),
        lambda d: d.pop("steps"),
    ],
)
def test_malformed_plans_are_rejected(mutate):
    d = plan_dict([step("s1")])
    mutate(d)
    with pytest.raises(PlanInvalid):
        parse(d)


def test_parser_accepts_markdown_fences_and_surrounding_text():
    raw = "Sure! Here is the plan:\n```json\n" + json.dumps(plan_dict([step("s1")])) + "\n```\nHope it helps."
    assert parse_plan(raw).steps[0].id == "s1"


@pytest.mark.parametrize("raw", ["", "no json here", "{broken json", "[1,2,3]", '{"a": 1}'])
def test_parser_rejects_non_plans_with_a_readable_error(raw):
    with pytest.raises(PlanInvalid) as e:
        parse_plan(raw)
    assert e.value.errors and all(isinstance(x, str) for x in e.value.errors)


def test_source_cannot_be_injected_by_the_llm():
    p = parse(plan_dict([step("s1")], source="rules"))
    assert p.source == ""  # planner khud lagata hai


def test_extra_fields_from_the_llm_are_ignored():
    d = plan_dict([{**step("s1"), "priority": "high"}], mood="happy")
    assert parse(d).steps[0].id == "s1"


def test_execution_levels_group_independent_steps_for_parallel_runs():
    p = parse(plan_dict([step("s1"), step("s2"), step("s3", "seo", ["s1"]), step("s4", "content", ["s2", "s3"])]))
    assert execution_levels(p) == [["s1", "s2"], ["s3"], ["s4"]]


def test_execution_levels_single_chain_and_all_parallel():
    chain = parse(plan_dict([step("s1"), step("s2", deps=["s1"]), step("s3", deps=["s2"])]))
    assert execution_levels(chain) == [["s1"], ["s2"], ["s3"]]
    flat = parse(plan_dict([step("s1"), step("s2"), step("s3")]))
    assert execution_levels(flat) == [["s1", "s2", "s3"]]


def test_validate_plan_is_the_gate_even_for_plans_built_in_code():
    bad = Plan(goal="Goal", success_criteria=["ok"], steps=[PlanStep(id="s1", agent="nope", instruction="Do something useful")])
    assert validate_plan(bad)
