"""Plan ka structure aur validation. LLM plan *suggest* karta hai, limits *code* enforce karta hai.

Plan JSON:
  {"goal", "deliverable", "success_criteria": [..], "steps": [{"id", "agent", "instruction", "depends_on": [..], "expected_output"}]}
Validation ki ghaltiyan insani zubaan mein list hoti hain, taake LLM ko wapas bhej kar plan theek karwaya ja sake."""
import json
import re
from collections.abc import Sequence

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.manager.catalogue import AGENTS, MAX_STEPS

STEP_ID = re.compile(r"[a-z][a-z0-9_]{0,19}")


class PlanInvalid(Exception):
    def __init__(self, errors: Sequence[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = list(errors)


class PlanStep(BaseModel):
    id: str = Field(max_length=20)
    agent: str = Field(max_length=30)
    instruction: str = Field(min_length=10, max_length=1000)
    depends_on: list[str] = Field(default_factory=list, max_length=MAX_STEPS)
    expected_output: str = Field(default="", max_length=300)

    @field_validator("instruction", "expected_output")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class Plan(BaseModel):
    goal: str = Field(min_length=3, max_length=300)
    deliverable: str = Field(default="", max_length=300)
    success_criteria: list[str] = Field(min_length=1, max_length=5)
    steps: list[PlanStep] = Field(min_length=1)  # upper limit validate_plan() mein, saaf message ke liye
    source: str = ""  # "rules" ya "llm:<model>": planner lagata hai, LLM nahi

    @field_validator("success_criteria")
    @classmethod
    def _criteria(cls, v: list[str]) -> list[str]:
        v = [c.strip() for c in v]
        if any(not c or len(c) > 200 for c in v):
            raise ValueError("each success criterion must be 1-200 characters")
        return v


def _find_cycle(steps: Sequence[PlanStep]) -> list[str] | None:
    """Kahn's algorithm: jo steps ke indegree kabhi 0 nahi hote wohi cycle mein ya us par nirbhar hain."""
    known = {s.id for s in steps}
    indeg = {s.id: sum(1 for d in set(s.depends_on) if d in known) for s in steps}
    ready = [i for i, n in indeg.items() if n == 0]
    seen = 0
    while ready:
        cur = ready.pop()
        seen += 1
        for s in steps:
            if cur in s.depends_on and s.id != cur:
                indeg[s.id] -= 1
                if indeg[s.id] == 0:
                    ready.append(s.id)
    stuck = sorted(i for i, n in indeg.items() if n > 0)
    return stuck if seen < len(steps) else None


def validate_plan(plan: Plan) -> list[str]:
    """Khali list = plan theek hai."""
    errors: list[str] = []
    steps = plan.steps
    if len(steps) > MAX_STEPS:
        errors.append(f"too many steps ({len(steps)}); the maximum is {MAX_STEPS}")
    ids = [s.id for s in steps]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append(f'step id "{dup}" is used more than once')
    for s in steps:
        if not STEP_ID.fullmatch(s.id):
            errors.append(f'step id "{s.id}" is invalid (use lowercase letters, digits, underscore; start with a letter; max 20)')
        if s.agent not in AGENTS:
            hint = " (QA runs automatically after the steps; do not plan it)" if s.agent == "qa" else ""
            errors.append(f'step "{s.id}" uses unknown agent "{s.agent}"{hint}; allowed: {", ".join(AGENTS)}')
        if s.id in s.depends_on:
            errors.append(f'step "{s.id}" depends on itself')
        if len(set(s.depends_on)) != len(s.depends_on):
            errors.append(f'step "{s.id}" lists the same dependency twice')
        for d in s.depends_on:
            if d not in ids:
                errors.append(f'step "{s.id}" depends on unknown step "{d}"')
    if not errors:  # cycle check tabhi meaningful jab ids/deps saaf hon
        cycle = _find_cycle(steps)
        if cycle:
            errors.append(f"the dependencies form a cycle involving: {', '.join(cycle)}")
    return errors


def parse_plan(text: str) -> Plan:
    """LLM ke jawab se JSON nikaal kar Plan banata hai (markdown fences aur aas-paas ka text chal jata hai) aur validate karta hai."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise PlanInvalid(["the answer contains no JSON object"])
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise PlanInvalid([f"the JSON could not be parsed: {exc.msg} (line {exc.lineno}, column {exc.colno})"]) from exc
    if not isinstance(data, dict):
        raise PlanInvalid(["the JSON must be an object"])
    data.pop("source", None)  # source LLM se nahi aata
    try:
        plan = Plan.model_validate(data)
    except ValidationError as exc:
        raise PlanInvalid([f'{".".join(str(p) for p in e["loc"])}: {e["msg"]}' for e in exc.errors()][:10]) from exc
    errors = validate_plan(plan)
    if errors:
        raise PlanInvalid(errors)
    return plan


def execution_levels(plan: Plan) -> list[list[str]]:
    """Steps ko "lehron" mein baantta hai: ek lehar ke steps aapas mein independent, yani parallel chal sakte hain (Day 10)."""
    remaining = {s.id: set(s.depends_on) for s in plan.steps}
    levels: list[list[str]] = []
    done: set[str] = set()
    while remaining:
        ready = sorted(i for i, deps in remaining.items() if deps <= done)
        if not ready:
            raise PlanInvalid(["the dependencies form a cycle"])
        levels.append(ready)
        done.update(ready)
        for i in ready:
            del remaining[i]
    return levels
