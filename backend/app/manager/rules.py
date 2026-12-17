"""Offline planner: keywords se plan, koi LLM nahi. Fake provider (default) ke saath chalta hai, is liye development mein
paisa aur network nahi lagta. Yeh asli Manager ki jagah nahi: sirf wohi sawal hal karta hai jo keywords se pehchane jayen."""
import re

from app.manager.plan import Plan, PlanStep

_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("research", ("research", "competitor", "market", "find", "source", "compare", "pricing", "trend", "investigate", "study")),
    ("data_analyst", ("csv", "excel", "spreadsheet", "data", "analy", "statistic", "numbers", "chart")),
    ("seo", ("seo", "keyword", "backlink", "ranking", "meta description", "serp")),
    ("developer", ("code", "script", "bug", "function", "program", "python", "javascript", "debug")),
    ("content", ("write", "blog", "article", "email", "post", "draft", "copy", "report", "summar", "proposal", "caption")),
]
_TEMPLATES = {
    "research": "Research the topic of this task and collect the key findings with their sources",
    "data_analyst": "Analyse the data relevant to this task and report the key numbers",
    "seo": "Identify the keywords and on-page improvements relevant to this task",
    "developer": "Write or fix the code needed for this task and explain it",
    "content": "Write the final deliverable for this task, using the findings of the earlier steps",
}


def _short(request: str, n: int = 160) -> str:
    one = " ".join(request.split())
    return one if len(one) <= n else one[: n - 1].rstrip() + "…"


def rule_based_plan(request: str, *, has_data_file: bool = False) -> Plan:
    text = request.lower()
    chosen = [a for a, words in _KEYWORDS if any(re.search(r"\b" + re.escape(w), text) for w in words)]
    if has_data_file and "data_analyst" not in chosen:
        chosen.append("data_analyst")  # user ne CSV di hai: uska analysis lazmi
        chosen.sort(key=[a for a, _ in _KEYWORDS].index)
    if not chosen:
        chosen = ["research", "content"]
    ids = {agent: f"s{i}" for i, agent in enumerate(chosen, 1)}
    steps: list[PlanStep] = []
    for agent in chosen:
        if agent == "content":
            deps = [ids[a] for a in ("research", "data_analyst", "seo") if a in ids]
        elif agent == "seo":
            deps = [ids["research"]] if "research" in ids else []
        else:
            deps = []
        steps.append(
            PlanStep(
                id=ids[agent],
                agent=agent,
                instruction=f"{_TEMPLATES[agent]}: {_short(request)}",
                depends_on=deps,
                expected_output="Structured findings for the next steps" if agent != "content" else "The finished text",
            )
        )
    goal = _short(request, 120)
    if len(goal) < 3:
        goal = "Complete the requested task"
    return Plan(
        goal=goal,
        deliverable="Result of the task, checked by QA",
        success_criteria=["Addresses what the request asks for", "Claims are supported by findings or data"],
        steps=steps,
        source="rules",
    )
