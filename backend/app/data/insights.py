"""Profile se facts (har ek ka id F1, F2...), charts aur data-quality notes. Sab code se, koi model nahi.

Har fact ek chhota, sacha jumla hai jis ke numbers seedha hisaab se aaye. Narrative (LLM ya rules) sirf in facts ko cite karta hai."""
from __future__ import annotations

import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations
from typing import Any

from app.data.profile import Column, Profile, fmt, num

MAX_FACTS = 40
MAX_CHARTS = 5
HIST_BINS = 8
MAX_POINTS = 60
CAT_MIN, CAT_MAX = 2, 12
CORR_MIN_ROWS = 5
CORR_MIN_R = 0.5
MAX_CORR_COLS = 8


@dataclass
class Analysis:
    facts: list[dict[str, str]]
    charts: list[dict[str, Any]]
    notes: list[str]


def _pct(part: float, whole: float) -> str:
    return f"{part / whole * 100:.1f}%"


def _usable_numbers(p: Profile) -> list[Column]:
    return [c for c in p.columns if c.type == "number" and c.count >= 1]


def _categories(p: Profile) -> list[Column]:
    return [c for c in p.columns if c.type == "text" and not c.identifier and CAT_MIN <= c.distinct <= CAT_MAX and c.count >= 2]


def _histogram(col: Column) -> dict[str, Any] | None:
    vals = [v for v in col.numbers if v is not None]
    if len(vals) < CORR_MIN_ROWS:
        return None
    lo, hi = min(vals), max(vals)
    if lo == hi:
        data = [{"label": fmt(lo), "value": len(vals)}]
    else:
        width = (hi - lo) / HIST_BINS
        counts = [0] * HIST_BINS
        for v in vals:
            counts[min(int((v - lo) / width), HIST_BINS - 1)] += 1  # max aakhri bin mein
        data = [{"label": f"{fmt(lo + width * i)}–{fmt(lo + width * (i + 1))}", "value": c} for i, c in enumerate(counts)]
    return {"id": f"hist-{col.name}", "type": "histogram", "title": f"Distribution of {col.name}", "x_label": col.name, "y_label": "Rows", "data": data}


def _group_sum(cat: Column, val: Column) -> list[tuple[str, Decimal]]:
    sums: dict[str, Decimal] = defaultdict(Decimal)
    for t, v in zip(cat.texts, val.numbers):
        if t is not None and v is not None:
            sums[t] += v
    return sorted(sums.items(), key=lambda kv: (-kv[1], kv[0]))


def _bucket(d, span_days: int, level: str) -> str:
    return {"day": d.strftime("%Y-%m-%d"), "month": d.strftime("%Y-%m"), "year": d.strftime("%Y")}[level]


def _time_series(dcol: Column, val: Column) -> tuple[str, list[tuple[str, Decimal]]] | None:
    """Din agar span <= 62 din, warna mahina, warna saal; <= 60 points. Kam data par har din ki line bekaar dikhti hai."""
    span = int((dcol.stats or {}).get("span_days", 0))
    order = ["day"] if span <= 62 else ["month", "year"]
    for level in order:
        sums: dict[str, Decimal] = defaultdict(Decimal)
        for d, v in zip(dcol.dates, val.numbers):
            if d is not None and v is not None:
                sums[_bucket(d, span, level)] += v
        if 2 <= len(sums) <= MAX_POINTS:
            return level, sorted(sums.items())
    return None


def _correlations(p: Profile) -> list[tuple[float, Column, Column, int]]:
    cols = [c for c in _usable_numbers(p) if c.distinct >= 2][:MAX_CORR_COLS]
    out: list[tuple[float, Column, Column, int]] = []
    for a, b in combinations(cols, 2):
        pairs = [(float(x), float(y)) for x, y in zip(a.numbers, b.numbers) if x is not None and y is not None]
        if len(pairs) < CORR_MIN_ROWS:
            continue
        try:
            r = statistics.correlation([x for x, _ in pairs], [y for _, y in pairs])
        except statistics.StatisticsError:
            continue  # ek column pairs mein constant
        if abs(r) >= CORR_MIN_R:
            out.append((round(r, 3), a, b, len(pairs)))
    out.sort(key=lambda t: (-abs(t[0]), t[1].name, t[2].name))
    return out[:3]


def build_analysis(p: Profile) -> Analysis:
    facts: list[tuple[str, str]] = []
    notes: list[str] = []
    charts: list[dict[str, Any]] = []

    ncols = len(p.columns)
    facts.append(("size", f"The file has {p.rows:,} rows and {ncols} columns."))

    for c in p.columns:
        if c.type == "number" and c.stats:
            s = c.stats
            line = f"Column '{c.name}' (number): mean {fmt(s['mean'])}, median {fmt(s['median'])}, minimum {fmt(s['min'])}, maximum {fmt(s['max'])}, total {fmt(s['sum'])} over {c.count:,} values"
            if "std" in s:
                line += f", standard deviation {fmt(s['std'])}"
            facts.append(("number", line + "."))
        elif c.type == "date" and c.stats:
            facts.append(("date", f"Column '{c.name}' (date) runs from {c.stats['min'][:10]} to {c.stats['max'][:10]}, a span of {c.stats['span_days']:,} days."))
        elif c.type == "text" and c.top and not c.identifier:
            v, n = c.top[0]
            facts.append(("text", f"Column '{c.name}' (text) has {c.distinct:,} distinct values; the most common is '{v[:60]}' ({n:,} rows, {_pct(n, c.count)})."))

    for c in p.columns:
        if c.missing:
            facts.append(("missing", f"Column '{c.name}' has {c.missing:,} missing values ({_pct(c.missing, p.rows)} of rows)."))
    for c in p.columns:
        if c.invalid:
            kind = "numbers" if c.type == "number" else "dates"
            notes.append(f"Column '{c.name}' is mostly {kind}, but {c.invalid:,} values could not be read as {kind} and were left out of the statistics.")
    if p.ragged_rows:
        notes.append(f"{p.ragged_rows:,} rows had a different number of cells than the header; they were padded or trimmed.")

    for r, a, b, n in _correlations(p):
        strength = "strongly" if abs(r) >= 0.8 else "moderately"
        way = "move together" if r > 0 else "move in opposite directions"
        facts.append(("correlation", f"Columns '{a.name}' and '{b.name}' {way} {strength} (correlation {r:.2f} across {n:,} rows)."))

    numbers, cats = _usable_numbers(p), _categories(p)
    if cats and numbers:
        cat, val = cats[0], numbers[0]
        groups = _group_sum(cat, val)
        if len(groups) >= 2:
            total = sum((v for _, v in groups), Decimal(0))
            top_name, top_val = groups[0]
            share = f", {_pct(float(top_val), float(total))} of the total" if total > 0 and all(v >= 0 for _, v in groups) else ""
            facts.append(("group", f"The highest total '{val.name}' by '{cat.name}' is '{top_name[:60]}' ({fmt(top_val)}{share}); the lowest is '{groups[-1][0][:60]}' ({fmt(groups[-1][1])})."))
            charts.append({"id": "group", "type": "bar", "title": f"Total {val.name} by {cat.name}", "x_label": cat.name, "y_label": f"Total {val.name}", "data": [{"label": k[:40], "value": num(v)} for k, v in groups[:10]]})
    elif cats:
        cat = cats[0]
        charts.append({"id": "count", "type": "bar", "title": f"Rows by {cat.name}", "x_label": cat.name, "y_label": "Rows", "data": [{"label": v[:40], "value": n} for v, n in cat.top]})

    dates = [c for c in p.columns if c.type == "date" and c.count >= 2]
    if dates and numbers:
        ts = _time_series(dates[0], numbers[0])
        if ts:
            level, points = ts
            best = max(points, key=lambda kv: (kv[1], kv[0]))
            facts.append(("trend", f"The highest total '{numbers[0].name}' per {level} is {best[0]} ({fmt(best[1])})."))
            charts.append({"id": "trend", "type": "line", "title": f"{numbers[0].name} per {level}", "x_label": dates[0].name, "y_label": f"Total {numbers[0].name}", "data": [{"label": k, "value": num(v)} for k, v in points]})

    for c in numbers[:2]:
        h = _histogram(c)
        if h:
            charts.append(h)

    return Analysis(
        facts=[{"id": f"F{i}", "kind": k, "text": t} for i, (k, t) in enumerate(facts[:MAX_FACTS], 1)],
        charts=charts[:MAX_CHARTS],
        notes=notes,
    )


# ---- narrative ka saboot: insights sirf maujooda facts cite karein aur apne numbers khud na banayen -------------------------------
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
SMALL_INT = 10  # "top 3", "two columns" jaisi chhoti ginti ko saboot nahi chahiye


def _numbers_in(text: str) -> set[str]:
    out = set()
    for m in _NUMBER.findall(text):
        t = m.replace(",", "").rstrip(".")
        if "." in t:
            t = t.rstrip("0").rstrip(".")
        out.add(t)
    return out


def verify_insights(items: Any, facts: list[dict[str, str]]) -> tuple[list[dict[str, Any]], int]:
    """LLM ke insights: har ek kam az kam ek maujood fact cite kare, aur uske numbers cite kiye hue facts mein hon.
    Wapas (rakhe hue, gira diye gaye ginti)."""
    if not isinstance(items, list):
        return [], 0
    by_id = {f["id"]: f["text"] for f in facts}
    kept: list[dict[str, Any]] = []
    dropped = 0
    for it in items:
        if not isinstance(it, dict) or not isinstance(it.get("text"), str) or not it["text"].strip():
            dropped += 1
            continue
        cited = [f for f in (it.get("facts") or []) if isinstance(f, str) and f in by_id] if isinstance(it.get("facts"), list) else []
        if not cited:
            dropped += 1
            continue
        allowed: set[str] = set()
        for f in cited:
            allowed |= _numbers_in(by_id[f])
        bad = [n for n in _numbers_in(it["text"]) if n not in allowed and not (n.isdigit() and int(n) <= SMALL_INT)]
        if bad:
            dropped += 1
            continue
        kept.append({"text": it["text"].strip()[:400], "facts": list(dict.fromkeys(cited))})
    return kept[:6], dropped
