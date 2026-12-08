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
