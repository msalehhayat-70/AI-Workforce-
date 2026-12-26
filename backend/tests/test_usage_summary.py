from datetime import date
from types import SimpleNamespace as NS

from app.usage.summary import MAX_DAYS, build_summary, window_start

TODAY = date(2026, 12, 19)


def totals(**kw):
    base = dict(cost=0, input_tokens=0, output_tokens=0, calls=0, tasks=0)
    base.update(kw)
    return NS(**base)


def test_window_start_includes_today():
    assert window_start(1, TODAY) == TODAY
    assert window_start(7, TODAY) == date(2026, 12, 13)
    assert window_start(999, TODAY) == window_start(MAX_DAYS, TODAY)
    assert window_start(0, TODAY) == TODAY


def test_empty_data_gives_zero_filled_days():
    s = build_summary(7, TODAY, totals(), [], [], [], [])
    assert len(s["by_day"]) == 7 and s["by_day"][0]["date"] == "2026-12-13" and s["by_day"][-1]["date"] == "2026-12-19"
    assert all(d["cost_usd"] == 0 and d["calls"] == 0 for d in s["by_day"])
    assert s["totals"]["cost_usd"] == 0 and s["tasks"]["total"] == 0 and s["by_model"] == [] and s["by_agent"] == []


def test_days_fill_in_place_and_ignore_out_of_window_rows():
    rows = [NS(day=date(2026, 12, 15), cost="0.5", calls=3), NS(day=date(2026, 11, 1), cost="9", calls=9), NS(day="x", cost=1, calls=1)]
    s = build_summary(7, TODAY, totals(cost="0.5", calls=3), rows, [], [], [])
    by = {d["date"]: d for d in s["by_day"]}
    assert by["2026-12-15"]["cost_usd"] == 0.5 and by["2026-12-15"]["calls"] == 3
    assert "2026-11-01" not in by and sum(d["cost_usd"] for d in s["by_day"]) == 0.5


def test_shares_add_up_and_zero_total_gives_zero_share():
    m = [NS(provider="gemini", model="a", cost="3", calls=3, input_tokens=10, output_tokens=5),
         NS(provider="gemini", model="b", cost="1", calls=1, input_tokens=1, output_tokens=1)]
    s = build_summary(30, TODAY, totals(cost="4", calls=4, tasks=2, input_tokens=11, output_tokens=6), [], m, [NS(agent="writer", cost="4", calls=4)], [NS(status="completed", n=2)])
    assert [x["share"] for x in s["by_model"]] == [75.0, 25.0] and s["by_agent"][0]["share"] == 100.0
    z = build_summary(30, TODAY, totals(), [], [NS(provider="fake", model="f", cost=0, calls=2, input_tokens=0, output_tokens=0)], [], [])
    assert z["by_model"][0]["share"] == 0.0


def test_bad_numbers_become_zero_never_crash():
    s = build_summary(3, TODAY, totals(cost=None, calls="x", tasks=-4), [NS(day=TODAY, cost="abc", calls=None)], [], [], [NS(status="running", n=-1)])
    assert s["totals"]["cost_usd"] == 0 and s["totals"]["calls"] == 0 and s["by_day"][-1]["cost_usd"] == 0 and s["tasks"]["by_status"] == {"running": 0}


def test_days_clamped_and_totals_present():
    assert build_summary(500, TODAY, totals(), [], [], [], [])["days"] == MAX_DAYS
    s = build_summary(30, TODAY, totals(cost="1.234567891", input_tokens=7, output_tokens=8, calls=2, tasks=1), [], [], [], [])
    assert s["totals"] == {"cost_usd": 1.234568, "calls": 2, "tasks_with_usage": 1, "input_tokens": 7, "output_tokens": 8}
    assert s["from"] == "2026-11-20" and s["to"] == "2026-12-19"
