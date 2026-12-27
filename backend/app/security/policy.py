"""Kaun sa route kitni baar: har rule ek (method, path, limit, window). Path `api_prefix` ke baad ka hissa hai."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    name: str
    methods: frozenset[str]
    pattern: "re.Pattern[str]"
    limit: int
    window: int  # seconds


def _r(name: str, methods: str, pattern: str, limit: int, window: int) -> Rule:
    return Rule(name, frozenset(methods.split("|")), re.compile(pattern), limit, window)


_ID = r"[^/]+"
ANY = "GET|POST|PUT|PATCH|DELETE|HEAD"

# Hadein ek IP ke liye hain aur jaan boojh kar kushada: aam user ko kabhi nahi lagengi, script ko rok degi.
RULES: tuple[Rule, ...] = (
    _r("login-minute", "POST", r"/auth/login", 10, 60),
    _r("login-hour", "POST", r"/auth/login", 60, 3600),
    _r("register", "POST", r"/auth/register", 5, 3600),
    _r("refresh", "POST", r"/auth/refresh", 60, 60),
    _r("task-create", "POST", r"/tasks", 20, 60),
    _r("task-act", "POST", rf"/tasks/{_ID}/(cancel|retry)", 20, 60),
    _r("report", "GET", rf"/tasks/{_ID}/report", 20, 60),
    _r("stream", "GET", rf"/tasks/{_ID}/stream", 60, 60),
    _r("upload", "POST", r"/files", 20, 60),
    _r("memory-write", "POST", r"/memories", 30, 60),
    _r("memory-delete", "DELETE", rf"/memories/{_ID}", 60, 60),
    _r("approval-act", "POST", rf"/approvals/{_ID}/(approve|reject|resend)", 30, 60),
    _r("health", ANY, r"/health(/.*)?", 120, 60),
)
GLOBAL = _r("global", ANY, r".*", 600, 60)


def normalise(path: str) -> str:
    """`/tasks/` aur `/tasks` ek hi route hain (FastAPI redirect karta hai), is liye rok mein bhi ek hi hon."""
    p = path.rstrip("/")
    return p if p else "/"


def rules_for(method: str, relative_path: str) -> list[Rule]:
    """Is request par lagne wale rules. `health` wali request global hadd se bahar hai (probes budget na khayen)."""
    m = method.upper()
    p = normalise(relative_path)
    hits = [r for r in RULES if m in r.methods and r.pattern.fullmatch(p)]
    if not any(r.name == "health" for r in hits) and m in GLOBAL.methods:
        hits.append(GLOBAL)
    return hits
