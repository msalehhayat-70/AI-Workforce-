import pytest

from app.delivery.message import BODY_MAX, build_payload, clean_subject, email_text, pick_deliverable, validate_email


# kinare ki whitespace strip hoti hai, andar ki nahi
@pytest.mark.parametrize("v", ["a@b.co", "first.last+tag@sub.example.com", "  x@y.io  ", "a@b.co\r\n"])
def test_valid_emails(v):
    assert validate_email(v) == v.strip()


@pytest.mark.parametrize("v", ["", "a", "a@b", "a@@b.co", "a b@c.co", "a@b.co\nBcc: x@y.co", "<a@b.co>", "a@b..co", "a..b@c.co", "a@-b.co", "x" * 250 + "@b.co", "a@b.co,c@d.co", None, 5])
def test_invalid_emails(v):
    with pytest.raises(ValueError):
        validate_email(v)  # type: ignore[arg-type]


def test_subject_strips_newlines_and_is_capped():
    s = clean_subject("Hi\r\nBcc: evil@x.co\tthere", sample=False)
    assert "\n" not in s and "\r" not in s and "\t" not in s
    assert len(clean_subject("x" * 500, sample=False)) == 150  # literal: constant badalne par bhi pakre
    assert len(clean_subject("x" * 500, sample=True)) == 150 and clean_subject("x" * 500, sample=True).startswith("[Sample] x")
    s2 = clean_subject("a\x00b\x07c\x1bd", sample=False)
    assert s2 == "a b c d"  # null/bell/escape bhi hat jate hain (sirf whitespace nahi)


def test_sample_prefix_and_empty_title_fallback():
    assert clean_subject("Report", sample=True) == "[Sample] Report"
    assert clean_subject("   ", sample=False) == "Your AI Workforce result"


def test_pick_prefers_last_content_step():
    outs = {"a": {"title": "T1", "body": "first"}, "b": {"title": "T2", "body": "second"}, "c": {"summary": "x", "findings": []}}
    assert pick_deliverable(["a", "b", "c"], outs) == {"title": "T2", "body": "second", "sample": False}


def test_pick_falls_back_to_analyst_then_research_then_none():
    analyst = {"dataset": {"filename": "s.csv"}, "summary": "Sales rose.", "facts": [{"id": "F1", "text": "Total is 5"}]}
    d = pick_deliverable(["a", "r"], {"a": analyst, "r": {"summary": "R", "findings": []}})
    assert d and d["title"] == "Analysis of s.csv" and "Total is 5" in d["body"]
    r = pick_deliverable(["r"], {"r": {"summary": "R sum", "findings": [], "simulated": True}})
    assert r == {"title": "Research summary", "body": "R sum", "sample": True}
    assert pick_deliverable(["x"], {"x": {"seo": 1}}) is None
    assert pick_deliverable(["x"], {}) is None
    assert pick_deliverable(["x"], {"x": {"body": "   "}}) is None


def test_pick_ignores_steps_not_in_plan_and_marks_sample():
    assert pick_deliverable(["a"], {"zzz": {"body": "no"}}) is None
    assert pick_deliverable(["a"], {"a": {"body": "yes", "title": "T", "simulated": True}})["sample"] is True  # type: ignore[index]


def test_build_payload_caps_body_and_strips_controls():
    p = build_payload({"title": "T", "body": "a\x00b\nc" + "z" * (BODY_MAX + 50), "sample": False})
    assert p is not None and len(p["body"]) <= BODY_MAX and "\x00" not in p["body"] and "a" in p["body"] and "\n" in p["body"]
    assert build_payload(None) is None and build_payload({"title": "T", "body": " \x00 ", "sample": False}) is None


def test_email_text_adds_footer_and_sample_banner():
    s, b = email_text({"subject": "[Sample] T", "body": "Hello", "sample": True})
    assert s == "[Sample] T" and b.startswith("SAMPLE:") and "Hello" in b and "after you approved" in b
    _, b2 = email_text({"subject": "T", "body": "Hello", "sample": False})
    assert "SAMPLE" not in b2 and "after you approved" in b2
