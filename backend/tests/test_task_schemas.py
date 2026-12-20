"""Task schemas ke tests (sirf pydantic, database nahi)."""
import pytest
from pydantic import ValidationError

from app.schemas.task import TITLE_MAX, TaskCreate, derive_title

REQ = "Research the top three competitors and summarise their pricing."


def test_title_derived_from_request_and_budget_default():
    t = TaskCreate(request=REQ)
    assert t.title == REQ and float(t.budget_usd) == 0.5


def test_long_request_title_is_one_short_line():
    t = TaskCreate(request="word\n" * 100)
    assert len(t.title) <= TITLE_MAX and t.title.endswith("…") and "\n" not in t.title


def test_explicit_title_is_cleaned_and_blank_title_falls_back():
    assert TaskCreate(request=REQ, title="  Pricing   study ").title == "Pricing study"
    assert TaskCreate(request=REQ, title="   ").title == REQ


@pytest.mark.parametrize(
    "kw",
    [
        {"request": "too short"},
        {"request": "   short   "},
        {"request": "x" * 5001},
        {"request": REQ, "budget_usd": 0},
        {"request": REQ, "budget_usd": -1},
        {"request": REQ, "budget_usd": 20.01},
        {"request": REQ, "title": "t" * 121},
    ],
)
def test_invalid_task_create_rejected(kw):
    with pytest.raises(ValidationError):
        TaskCreate(**kw)


def test_derive_title_exact_limit_not_shortened():
    assert derive_title("a" * TITLE_MAX) == "a" * TITLE_MAX


def test_task_detail_defaults_have_zero_usage_and_no_steps():
    from types import SimpleNamespace
    from datetime import datetime, timezone
    import uuid

    from app.schemas.task import TaskDetail

    t = SimpleNamespace(id=uuid.uuid4(), title="T", request="R" * 10, status="queued", budget_usd=0.5,
                        created_at=datetime.now(timezone.utc), completed_at=None, plan=None, result=None)
    d = TaskDetail.model_validate(t)
    assert d.usage.calls == 0 and d.usage.cost_usd == 0.0 and d.steps == []


def test_usage_out_serialises_numbers():
    from app.schemas.task import UsageOut

    assert UsageOut(calls=2, input_tokens=30, output_tokens=9, cost_usd=0.0021).model_dump() == {
        "calls": 2, "input_tokens": 30, "output_tokens": 9, "cost_usd": 0.0021}


def test_step_out_exposes_output_and_error_with_safe_defaults():
    import uuid

    from app.schemas.task import StepOut

    base = dict(id=uuid.uuid4(), step_key="s1", agent="research", instruction="Research the topic", status="pending", depends_on=[])
    s = StepOut(**base)
    assert s.output is None and s.error is None
    done = StepOut(**base, output={"summary": "x"}, error=None)
    assert done.output == {"summary": "x"}


def test_retry_request_budget_rules():
    from decimal import Decimal

    from app.schemas.task import RetryRequest

    assert RetryRequest().budget_usd is None
    assert RetryRequest(budget_usd="1.5").budget_usd == Decimal("1.5")
    assert RetryRequest.model_validate({}).budget_usd is None
    import pytest
    from pydantic import ValidationError

    for bad in (0, -1, 20.01, "abc", "1.23456"):
        with pytest.raises(ValidationError):
            RetryRequest(budget_usd=bad)
