"""Data Analyst ka core: haath se nikaale hue (known) numbers ke khilaf. Koi database ya model nahi."""
import statistics
from decimal import Decimal

import pytest

from app.data.errors import DataError
from app.data.insights import build_analysis, verify_insights
from app.data.profile import fmt, is_missing, parse_date, parse_number, profile_table
from app.data.table import Table, clean_header, decode, detect_delimiter, parse_csv

SALES = """region,product,units,price,order_date
North,Widget,10,2.50,2026-01-05
North,Gadget,5,10.00,2026-01-20
South,Widget,8,2.50,2026-02-03
South,Gadget,,10.00,2026-02-14
East,Widget,12,2.50,2026-03-01
East,Gadget,3,10.00,2026-03-15
North,Widget,7,2.50,2026-03-30
"""


def prof(text: str):
    return profile_table(parse_csv(text))


def col(p, name):
    return next(c for c in p.columns if c.name == name)


# ---- known numbers (haath se hisaab) -------------------------------------------------------------------------------------------
def test_known_numbers_for_units():
    s = col(prof(SALES), "units").stats
    # values 10,5,8,12,3,7 (ek missing): sum 45, mean 7.5, median (7+8)/2, sample std sqrt(53.5/5)
    assert (s["sum"], s["mean"], s["median"], s["min"], s["max"]) == (45.0, 7.5, 7.5, 3.0, 12.0)
    assert s["std"] == 3.2711


def test_known_numbers_for_price_and_counts():
    p = prof(SALES)
    s = col(p, "price").stats
    assert (s["sum"], s["mean"], s["median"]) == (40.0, 5.7143, 2.5)  # 40/7
    u = col(p, "units")
    assert (u.count, u.missing, u.distinct) == (6, 1, 6)
    region = col(p, "region")
    assert region.top == [("North", 3), ("East", 2), ("South", 2)]  # barabar counts: naam ke order mein
    assert p.rows == 7


def test_decimal_arithmetic_is_exact():
    s = col(prof("x\n0.1\n0.2\n0.3\n"), "x").stats
    assert s["sum"] == 0.6 and s["mean"] == 0.2  # float mein 0.1+0.2+0.3 = 0.6000000000000001


def test_rounding_is_half_up_not_float_banker():
    assert col(prof("x\n2.00005\n"), "x").stats["mean"] == 2.0001  # round(2.00005, 4) float mein 2.0 deta hai
    assert col(prof("x\n0.00015\n0.00025\n"), "x").stats["sum"] == 0.0004 and col(prof("x\n1.23455\n"), "x").stats["mean"] == 1.2346


def test_weak_correlation_is_not_reported():
    xs, ys = [1, 2, 3, 4, 5, 6], [3, 1, 4, 1, 5, 2]
    assert abs(statistics.correlation(xs, ys)) < 0.5  # tayyari: sach mein kamzor hai
    csv = "a,b\n" + "\n".join(f"{x},{y}" for x, y in zip(xs, ys))
    assert "correlation" not in " ".join(f["text"] for f in build_analysis(prof(csv)).facts)


def test_even_and_odd_median_and_single_value():
    assert col(prof("x\n1\n2\n3\n4\n"), "x").stats["median"] == 2.5
    assert col(prof("x\n9\n1\n5\n"), "x").stats["median"] == 5.0
    one = col(prof("x\n7\n"), "x").stats
    assert one["mean"] == 7.0 and "std" not in one  # n=1 par std banta hi nahi


def test_facts_contain_the_exact_numbers():
    a = build_analysis(prof(SALES))
    text = "\n".join(f["text"] for f in a.facts)
    assert "The file has 7 rows and 5 columns." in text
    assert "mean 7.5, median 7.5, minimum 3, maximum 12, total 45 over 6 values, standard deviation 3.2711" in text
    assert "Column 'units' has 1 missing values (14.3% of rows)." in text
    assert "The highest total 'units' by 'region' is 'North' (22, 48.9% of the total); the lowest is 'South' (8)." in text
    assert "The highest total 'units' per month is 2026-03 (22)." in text  # Jan 15, Feb 8, Mar 22
    assert "runs from 2026-01-05 to 2026-03-30, a span of 84 days" in text
    assert "Columns 'units' and 'price' move in opposite directions strongly (correlation -0.83 across 6 rows)." in text


def test_charts_have_the_right_data():
    a = build_analysis(prof(SALES))
    by = {c["id"]: c for c in a.charts}
    assert by["group"]["type"] == "bar"
    assert by["group"]["data"] == [{"label": "North", "value": 22.0}, {"label": "East", "value": 15.0}, {"label": "South", "value": 8.0}]
    assert by["trend"]["type"] == "line"
    assert by["trend"]["data"] == [{"label": "2026-01", "value": 15.0}, {"label": "2026-02", "value": 8.0}, {"label": "2026-03", "value": 22.0}]
    h = by["hist-units"]
    assert sum(d["value"] for d in h["data"]) == 6 and len(h["data"]) == 8  # sab values kisi bin mein, max aakhri bin mein
    assert h["data"][-1]["value"] >= 1
    assert all(isinstance(d["value"], (int, float)) for c in a.charts for d in c["data"])
    assert len(a.charts) <= 5


def test_correlation_matches_the_reference_value():
    xs, ys = [10, 5, 8, 12, 3, 7], [2.5, 10, 2.5, 2.5, 10, 2.5]
    assert round(statistics.correlation(xs, ys), 3) == -0.829  # haath ka hisaab -52.5 / sqrt(53.5*75)


def test_group_share_omitted_when_totals_can_be_negative():
    csv = "team,profit\nA,10\nA,-30\nB,5\nB,4\n"
    text = " ".join(f["text"] for f in build_analysis(prof(csv)).facts)
    assert "The highest total 'profit' by 'team' is 'B' (9); the lowest is 'A' (-20)." in text
    assert "of the total" not in text


def test_count_chart_when_no_numeric_column():
    a = build_analysis(prof("city\nLahore\nKarachi\nLahore\nIslamabad\nLahore\nKarachi\n"))
    assert a.charts[0]["type"] == "bar" and a.charts[0]["data"][0] == {"label": "Lahore", "value": 3}


def test_time_series_level_follows_the_span():
    def trend(text):
        return [c for c in build_analysis(prof(text)).charts if c["id"] == "trend"]

    day = trend("d,v\n2026-01-01,1\n2026-01-02,5\n2026-01-03,2\n")[0]
    assert day["title"] == "v per day" and day["data"][1] == {"label": "2026-01-02", "value": 5.0}
    month = trend("d,v\n2026-01-01,1\n2026-06-02,5\n2026-12-03,2\n")[0]
    assert month["title"] == "v per month" and [p["label"] for p in month["data"]] == ["2026-01", "2026-06", "2026-12"]
    monthly_8y = "d,v\n" + "\n".join(f"{2010 + m // 12}-{m % 12 + 1:02d}-15,{m}" for m in range(96))  # 96 mahine > 60 points
    year = trend(monthly_8y)[0]
    assert year["title"] == "v per year" and len(year["data"]) == 8
    assert not trend("d,v\n" + "\n".join(f"{y}-06-15,{y - 2000}" for y in range(2000, 2090)))  # 90 saal bhi >60: line nahi
    assert not trend("d,v\n2026-01-01,1\n2026-01-01,2\n")  # ek hi din: line nahi


# ---- type inference ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [("12", "12"), ("-5.5", "-5.5"), ("1,234.50", "1234.50"), ("$1,000", "1000"), ("€7", "7"), ("1e3", "1E+3"), ("+4", "4")])
def test_parse_number_accepts(raw, expected):
    assert parse_number(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", ["", "abc", "12abc", "00123", "NaN", "Infinity", "1e999", "1e16", "1,23", "12.", ".5", "--3", "0x10"])
def test_parse_number_rejects(raw):
    assert parse_number(raw) is None


def test_dates_are_iso_only():
    assert parse_date("2026-03-04").day == 4 and parse_date("2026/03/04 10:30").minute == 30 and parse_date("2026-03-04T10:30:15").second == 15
    for bad in ("03/04/2026", "2026-13-01", "2026-02-30", "yesterday", "2026-3-4"):
        assert parse_date(bad) is None


def test_column_is_number_when_90_percent_parse_and_invalid_are_counted():
    p = prof("x\n" + "\n".join(["1"] * 9 + ["oops"]) + "\n")
    c = col(p, "x")
    assert c.type == "number" and c.invalid == 1 and c.count == 9
    p2 = prof("x\n" + "\n".join(["1"] * 8 + ["a", "b"]) + "\n")
    assert col(p2, "x").type == "text"  # 80% < 90%


def test_missing_tokens_and_all_missing_column():
    for v in ("", " ", "NA", "n/a", "NaN", "null", "None", "-", "--", "?"):
        assert is_missing(v)
    c = col(prof("a,b\n1,\n2,NA\n"), "b")
    assert c.type == "text" and c.count == 0 and c.missing == 2 and c.stats is None


def test_identifier_columns_get_no_number_stats():
    p = prof("id,score\n1,5\n2,7\n3,9\n")
    assert col(p, "id").type == "text" and col(p, "id").identifier and col(p, "id").stats is None
    a = build_analysis(p)
    assert "Column 'id'" not in " ".join(f["text"] for f in a.facts)
    assert col(prof("customer_id,x\na1,1\na2,2\n"), "customer_id").identifier
    assert not col(prof("id,x\n1,1\n1,2\n"), "id").identifier  # repeat hoti hai: ID nahi, category


def test_leading_zero_codes_stay_text():
    assert col(prof("zip\n00123\n00456\n"), "zip").type == "text"


def test_constant_numeric_column_has_one_bin_and_no_correlation():
    a = build_analysis(prof("a,b\n5,1\n5,2\n5,3\n5,4\n5,5\n"))
    h = [c for c in a.charts if c["id"] == "hist-a"][0]
    assert h["data"] == [{"label": "5", "value": 5}]
    assert "correlation" not in " ".join(f["text"] for f in a.facts)


# ---- parsing safety ---------------------------------------------------------------------------------------------------------
def test_bom_semicolon_quotes_blank_lines_and_duplicate_headers():
    t = parse_csv("﻿Name;Name;;Note\n\n'a';1;2;\"x;y\"\n")
    assert t.delimiter == ";" and t.header == ["Name", "Name_2", "column_3", "Note"] and t.rows == [["'a'", "1", "2", "x;y"]]
    assert detect_delimiter("a\tb\tc\n") == "\t" and detect_delimiter("a|b\n") == "|" and detect_delimiter("single\n") == ","
    assert detect_delimiter('"a,b";c\n') == ";"  # quotes ke andar ka comma ginti mein nahi


def test_ragged_rows_are_padded_trimmed_and_counted():
    t = parse_csv("a,b,c\n1,2\n1,2,3,4\n1,2,3\n")
    assert t.rows == [["1", "2", ""], ["1", "2", "3"], ["1", "2", "3"]] and t.ragged_rows == 2
    assert "2 rows had a different number of cells" in " ".join(build_analysis(profile_table(t)).notes)


@pytest.mark.parametrize("raw,msg", [
    (b"", "empty"), (b"a,b\n", "no data rows"), (b"a\x00b,c\n1,2\n", "text CSV"), (b"\xff\xfe\x00a", "text CSV"),
    (b"a,b\n\xe9,2\n", "UTF-8"), (b"x" * (2 * 1024 * 1024 + 1), "larger than 2 MB"),
])
def test_bad_files_get_a_clear_message(raw, msg):
    with pytest.raises(DataError) as e:
        parse_csv(decode(raw))
    assert msg in e.value.user_message


def test_limits_on_rows_columns_and_cells():
    with pytest.raises(DataError, match="more than 60 columns"):
        parse_csv(",".join(f"c{i}" for i in range(61)) + "\n" + ",".join("1" for _ in range(61)))
    with pytest.raises(DataError, match="more than 3 rows"):
        parse_csv("a\n1\n2\n3\n4\n", max_rows=3)
    with pytest.raises(DataError, match="longer than 5 characters"):
        parse_csv("a\n123456\n", max_cell=5)


def test_error_messages_never_contain_file_content():
    with pytest.raises(DataError) as e:
        parse_csv("a\n" + "SECRET" * 10 + "\n", max_cell=5)
    assert "SECRET" not in e.value.user_message


def test_header_cleaning():
    assert clean_header(["  a\tb  ", "", "A", "a"]) == ["a b", "column_2", "A", "a_2"]
    assert len(clean_header(["x" * 500])[0]) == 80


def test_formula_like_cells_are_just_text():
    p = prof("name,v\n=HYPERLINK(1),1\n@SUM(A1),2\n")
    assert col(p, "name").type == "text" and col(p, "name").top[0][0].startswith(("=", "@"))  # kuch execute nahi hota


def test_fmt():
    assert [fmt(Decimal(x)) for x in ("12", "1234.5", "0.00001", "-0.00001", "1000000")] == ["12", "1,234.5", "0", "0", "1,000,000"]


# ---- narrative verification -------------------------------------------------------------------------------------------------
FACTS = [{"id": "F1", "kind": "size", "text": "The file has 1,200 rows and 5 columns."}, {"id": "F2", "kind": "group", "text": "The highest total 'sales' by 'region' is 'North' (400, 40.0% of the total)."}]


def test_verify_keeps_grounded_insights():
    items = [{"text": "North leads with 400, about 40% of sales.", "facts": ["F2"]}, {"text": "There are 1200 rows.", "facts": ["F1"]}]
    kept, dropped = verify_insights(items, FACTS)
    assert [k["facts"] for k in kept] == [["F2"], ["F1"]] and dropped == 0


@pytest.mark.parametrize("item", [
    {"text": "North leads with 450.", "facts": ["F2"]},  # number banaya hua
    {"text": "North leads.", "facts": ["F9"]},  # fact maujood nahi
    {"text": "North leads.", "facts": []}, {"text": "North leads."}, {"text": "North leads.", "facts": "F2"},
    {"text": "There are 1200 rows.", "facts": ["F2"]},  # number doosre fact ka, cite kiye hue ka nahi
    {"text": "  ", "facts": ["F1"]}, {"facts": ["F1"]}, "just a string", 5, None,
])
def test_verify_drops_ungrounded_insights(item):
    kept, dropped = verify_insights([item], FACTS)
    assert kept == [] and dropped == 1


def test_verify_small_numbers_free_and_formats_normalised():
    kept, _ = verify_insights([{"text": "Top 3 regions; North has 400.0 sales.", "facts": ["F2"]}], FACTS)
    assert len(kept) == 1
    assert verify_insights("nope", FACTS) == ([], 0) and verify_insights(None, FACTS) == ([], 0)


def test_verify_caps_and_dedupes():
    items = [{"text": f"North has 400 ({i}).", "facts": ["F2", "F2", "F2"]} for i in range(10)]
    kept, _ = verify_insights(items, FACTS)
    assert len(kept) <= 6 and kept[0]["facts"] == ["F2"]


def test_table_dataclass_defaults():
    assert Table(["a"], [["1"]], ",").ragged_rows == 0
