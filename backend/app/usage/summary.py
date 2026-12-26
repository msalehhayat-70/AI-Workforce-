"""Usage summary ki shakal (DB ke baghair test hoti hai). Khali din 0 se bhare jate hain taake chart mein suraakh na ho."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Iterable

MIN_DAYS = 1
MAX_DAYS = 90


def _num(v: Any) -> float:
    try:
        return round(float(v if v is not None else 0), 6)
    except (TypeError, ValueError):
        return 0.0


def _int(v: Any) -> int:
    try:
        return max(0, int(v if v is not None else 0))
    except (TypeError, ValueError):
        return 0


def window_start(days: int, today: date) -> date:
    """Aaj samet `days` din: days=7 matlab aaj aur pichle 6 din."""
    days = min(MAX_DAYS, max(MIN_DAYS, days))
    return today - timedelta(days=days - 1)


def build_summary(days: int, today: date, totals: Any, by_day: Iterable[Any], by_model: Iterable[Any],
                  by_agent: Iterable[Any], by_status: Iterable[Any]) -> dict[str, Any]:
    days = min(MAX_DAYS, max(MIN_DAYS, days))
    start = window_start(days, today)
    cost_by_day: dict[date, tuple[float, int]] = {}
    for r in by_day:
        if isinstance(r.day, date):
            cost_by_day[r.day] = (_num(r.cost), _int(r.calls))
    series = []
    for i in range(days):
        d = start + timedelta(days=i)
        c, n = cost_by_day.get(d, (0.0, 0))
        series.append({"date": d.isoformat(), "cost_usd": c, "calls": n})

    total_cost = _num(totals.cost) if totals is not None else 0.0

    def share(c: float) -> float:
        return round(c / total_cost * 100, 1) if total_cost > 0 else 0.0

    models = [{"provider": str(r.provider), "model": str(r.model), "cost_usd": _num(r.cost), "calls": _int(r.calls),
               "input_tokens": _int(r.input_tokens), "output_tokens": _int(r.output_tokens), "share": share(_num(r.cost))} for r in by_model]
    agents = [{"agent": str(r.agent), "cost_usd": _num(r.cost), "calls": _int(r.calls), "share": share(_num(r.cost))} for r in by_agent]
    statuses = {str(r.status): _int(r.n) for r in by_status}
    return {
        "days": days, "from": start.isoformat(), "to": today.isoformat(),
        "totals": {"cost_usd": total_cost, "calls": _int(getattr(totals, "calls", 0)), "tasks_with_usage": _int(getattr(totals, "tasks", 0)),
                   "input_tokens": _int(getattr(totals, "input_tokens", 0)), "output_tokens": _int(getattr(totals, "output_tokens", 0))},
        "by_day": series, "by_model": models, "by_agent": agents,
        "tasks": {"total": sum(statuses.values()), "by_status": statuses},
    }


__all__ = ["build_summary", "window_start", "MIN_DAYS", "MAX_DAYS", "Decimal"]
