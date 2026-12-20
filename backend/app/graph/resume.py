"""Resume: worker beech mein mar gaya ya user ne failed task "retry" kiya. Naya worker plan dobara nahi banata (LLM ka kharcha) aur jo steps
complete ho chuke unhein dobara nahi chalata: sirf adhoore, failed aur skipped steps dobara chalte hain.

`build_resume` pure function hai (DB ke baghair test hoti hai). `DbResumeStore` (resume_store.py) use DB se jorta hai."""
import json
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from app.manager.plan import Plan, validate_plan

RESETTABLE = ("running", "failed", "skipped")


@dataclass(frozen=True)
class ResumePoint:
    plan: Plan
    done: dict[str, dict[str, Any]]  # complete steps ke outputs (inhein dobara nahi chalana)
    reset: list[str] = field(default_factory=list)  # jo steps dobara pending hue


def build_resume(plan_json: Any, rows: list[tuple[str, str, Any]]) -> ResumePoint | None:
    """None = resume nahi ho sakta, nayi plan banao (plan nahi hai, kharab hai, ya steps plan se nahi milte)."""
    if not plan_json:
        return None
    try:
        plan = Plan.model_validate(json.loads(plan_json) if isinstance(plan_json, str) else plan_json)
    except (ValidationError, ValueError):
        return None
    if validate_plan(plan):
        return None
    status = {key: (st, out) for key, st, out in rows}
    if set(status) != {s.id for s in plan.steps} or len(rows) != len(status):
        return None
    done: dict[str, dict[str, Any]] = {}
    reset: list[str] = []
    for s in plan.steps:
        st, out = status[s.id]
        if st == "completed" and isinstance(out, dict):
            done[s.id] = out
        elif st in RESETTABLE or st == "completed":  # completed lekin output ghayab: dobara chalao
            reset.append(s.id)
    return ResumePoint(plan, done, reset)
