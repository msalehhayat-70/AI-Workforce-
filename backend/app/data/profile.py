"""Har column ka type aur stats. Numbers `Decimal` mein (float ki galati nahi), taake "known CSV par sahi numbers" sach ho."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from typing import Any

from app.data.table import Table

MISSING = frozenset({"", "na", "n/a", "nan", "null", "none", "-", "--", "?"})
TYPE_SHARE = 0.9  # itne hisse values parse hon to column us type ka
MAX_ABS = Decimal("1e15")
TOP_N = 5
_NUM = re.compile(r"^[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?$")
_DATE = re.compile(r"^\d{4}[-/]\d{2}[-/]\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?$")
_CURRENCY = "$€£"
_ID_NAME = re.compile(r"(^|[\s_\-])(id|uuid|guid)$", re.IGNORECASE)


def is_missing(v: str) -> bool:
    return v.strip().lower() in MISSING


def parse_number(v: str) -> Decimal | None:
    t = v.strip().lstrip(_CURRENCY).strip()
    if not _NUM.match(t):
        return None
    digits = t.lstrip("+-")
    if len(digits) > 1 and digits[0] == "0" and digits[1].isdigit():
        return None  # "00123": ID/zip jaisa, number nahi
    try:
        d = Decimal(t.replace(",", ""))
    except InvalidOperation:
        return None
    if not d.is_finite() or abs(d) > MAX_ABS:
        return None
    return d


def parse_date(v: str) -> datetime | None:
    t = v.strip()
    if not _DATE.match(t):
        return None
    try:
        return datetime.fromisoformat(t.replace("/", "-"))
    except ValueError:
        return None


def q4(d: Decimal) -> Decimal:
    return d.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def num(d: Decimal) -> float:
    """JSON ke liye: 4 decimal tak gol, 12.0 ki jagah 12.0 hi (float)."""
    return float(q4(d))


def fmt(d: Decimal | float) -> str:
    """Insan ke liye: 1,234.5 (4 decimal tak, faltu zero nahi)."""
    dd = q4(d if isinstance(d, Decimal) else Decimal(str(d)))
    s = f"{dd:,.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


@dataclass
class Column:
    name: str
    type: str  # "number" | "date" | "text"
    count: int  # missing ke baghair
    missing: int
    invalid: int = 0  # number/date column mein jo values parse nahi huin
    distinct: int = 0
    identifier: bool = False
    stats: dict[str, Any] | None = None
    top: list[tuple[str, int]] = field(default_factory=list)
    # andar ke kaam ke liye (JSON mein nahi jate): har row ke liye typed value ya None
    numbers: list[Decimal | None] = field(default_factory=list, repr=False)
    dates: list[datetime | None] = field(default_factory=list, repr=False)
    texts: list[str | None] = field(default_factory=list, repr=False)

    def public(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name, "type": self.type, "count": self.count, "missing": self.missing, "distinct": self.distinct}
        if self.invalid:
            out["invalid"] = self.invalid
        if self.identifier:
            out["identifier"] = True
        if self.stats is not None:
            out["stats"] = self.stats
        if self.top:
            out["top"] = [{"value": v[:60], "count": c} for v, c in self.top]
        return out


@dataclass
class Profile:
    rows: int
    columns: list[Column]
    ragged_rows: int
    delimiter: str


def _number_stats(values: list[Decimal]) -> dict[str, Any]:
    n = len(values)
    with localcontext() as ctx:
        ctx.prec = 50
        total = sum(values, Decimal(0))
        mean = total / n
        ordered = sorted(values)
        mid = n // 2
        median = ordered[mid] if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2
        stats: dict[str, Any] = {"sum": num(total), "mean": num(mean), "median": num(median), "min": num(ordered[0]), "max": num(ordered[-1])}
        if n >= 2:
            var = sum(((v - mean) ** 2 for v in values), Decimal(0)) / (n - 1)  # sample (n-1)
            stats["std"] = num(var.sqrt())
    return stats


def profile_table(table: Table) -> Profile:
    cols: list[Column] = []
    for i, name in enumerate(table.header):
        raw = [r[i] for r in table.rows]
        present = [(j, v.strip()) for j, v in enumerate(raw) if not is_missing(v)]
        missing = len(raw) - len(present)
        nums = [parse_number(v) for _, v in present]
        n_ok = sum(1 for x in nums if x is not None)
        dts = [parse_date(v) for _, v in present]
        d_ok = sum(1 for x in dts if x is not None)
        total = len(present)
        distinct_all = len({v for _, v in present})
        identifier = bool(_ID_NAME.search(name)) and total > 0 and distinct_all == total

        if total and n_ok / total >= TYPE_SHARE and not identifier:
            col = Column(name, "number", n_ok, missing, invalid=total - n_ok)
            col.numbers = [None] * len(raw)
            for (j, _), x in zip(present, nums):
                col.numbers[j] = x
            vals = [x for x in nums if x is not None]
            col.distinct = len(set(vals))
            col.stats = _number_stats(vals)
        elif total and d_ok / total >= TYPE_SHARE:
            col = Column(name, "date", d_ok, missing, invalid=total - d_ok)
            col.dates = [None] * len(raw)
            for (j, _), x in zip(present, dts):
                col.dates[j] = x
            vals_d = [x for x in dts if x is not None]
            col.distinct = len({x for x in vals_d})
            col.stats = {"min": min(vals_d).isoformat(), "max": max(vals_d).isoformat(), "span_days": (max(vals_d) - min(vals_d)).days}
        else:
            col = Column(name, "text", total, missing, identifier=identifier)
            col.texts = [None] * len(raw)
            for j, v in present:
                col.texts[j] = v
            counter = Counter(v for _, v in present)
            col.distinct = len(counter)
            col.top = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_N]
        cols.append(col)
    return Profile(rows=len(table.rows), columns=cols, ragged_rows=table.ragged_rows, delimiter=table.delimiter)
