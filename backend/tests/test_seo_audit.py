"""SEO audit: fixture pages ke saath exact issues (roadmap ka test: 'fixture page ke issues pakre')."""
import pytest

from app.seo.audit import audit_html, audit_markdown, looks_like_html, suggest_meta, top_terms

GOOD = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Solar panel costs and savings guide for homeowners</title>
<meta name="description" content="A plain guide to what solar panels cost, how much they save each year, and how long they take to pay for themselves at home.">
<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="canonical" href="https://example.com/solar">
<meta property="og:title" content="Solar guide"><meta property="og:description" content="Costs and savings"></head>
<body><h1>Solar panel costs</h1><h2>What it costs</h2><p>%s</p><img src="a.png" alt="A roof with panels"><a href="/pricing">Pricing</a></body></html>"""
WORDS = " ".join(["solar panels save money on electricity bills for homeowners every year"] * 40)

BAD = """<html><head></head><body><h1>One</h1><h1>Two</h1><h3>Skipped</h3><img src="x.png"><img src="y.png" alt="ok"><p>Short.</p>
<script>var a = "ignored words ignored words ignored words";</script></body></html>"""


def ids(a):
    return {i.id for i in a.issues}


def test_a_good_page_has_no_errors_or_warnings():
    a = audit_html(GOOD % WORDS)
    assert [i.id for i in a.issues if i.severity in ("error", "warning")] == [], a.issues
    assert a.score >= 96


def test_the_bad_fixture_page_is_caught_issue_by_issue():
    a = audit_html(BAD)
    assert ids(a) >= {"title-missing", "description-missing", "h1-multiple", "heading-skip", "img-alt-missing", "lang-missing", "viewport-missing", "thin-content", "canonical-missing", "no-internal-links", "og-missing"}
    sev = {i.id: i.severity for i in a.issues}
    assert sev["title-missing"] == "error" and sev["img-alt-missing"] == "error" and sev["h1-multiple"] == "warning" and sev["canonical-missing"] == "info"
    assert a.stats["images"] == 2 and a.stats["images_without_alt"] == 1 and a.stats["h1_count"] == 2
    assert "1 of 2 image" in next(i.message for i in a.issues if i.id == "img-alt-missing")


def test_script_text_is_not_counted_as_words():
    assert audit_html(BAD).stats["words"] < 10


def test_score_is_computed_from_severity():
    a = audit_html(BAD)
    expected = 100 - sum({"error": 15, "warning": 7, "info": 2}[i.severity] for i in a.issues)
    assert a.score == max(0, expected)
    assert audit_html("<p>x</p>").score >= 0


@pytest.mark.parametrize(
    "title, expected",
    [("", "title-missing"), ("Short", "title-short"), ("T" * 80, "title-long")],
)
def test_title_rules(title, expected):
    assert expected in ids(audit_html(f"<html lang=en><head><title>{title}</title></head><body><h1>x</h1></body></html>"))


@pytest.mark.parametrize("desc, expected", [("tiny", "description-short"), ("d" * 200, "description-long")])
def test_description_rules(desc, expected):
    assert expected in ids(audit_html(f'<html><head><meta name="description" content="{desc}"></head></html>'))


def test_noindex_and_missing_alt_empty_alt_is_allowed():
    a = audit_html('<html><head><meta name="robots" content="noindex,follow"></head><body><img src="d.png" alt=""></body></html>')
    assert "noindex" in ids(a) and "img-alt-missing" not in ids(a)  # alt="" = sajawat, theek hai


def test_internal_links_are_counted():
    a = audit_html('<body><a href="/a">a</a><a href="https://x.com">x</a><a href="#top">t</a><a href="mailto:a@b.c">m</a><a href="page.html">p</a></body>')
    assert a.stats["links"] == 5 and a.stats["internal_links"] == 2


def test_huge_or_broken_html_does_not_crash():
    audit_html("<div" * 5000)
    audit_html("<<<>>>&&&" * 1000)
    audit_html("x" * 600_000)


def test_looks_like_html():
    assert looks_like_html("<!DOCTYPE html><p>x") and looks_like_html("<html lang='en'>") and looks_like_html("a <body class=x> b")
    assert not looks_like_html("Write a blog about <b>solar</b> panels") and not looks_like_html("plain request")


# ---- markdown
DRAFT = "# Solar panel costs and savings for homeowners\n\n## What panels cost\n\n" + ("Solar panels cost money but solar panels also save money for homeowners. " * 30) + "\n\n## Savings\n\nSee [the guide](https://example.com/guide) [S1].\n\n![A roof](roof.png)\n"


def test_good_markdown_draft():
    a = audit_markdown(DRAFT)
    assert a.title.startswith("Solar panel costs") and a.stats["h1_count"] == 1 and a.stats["images"] == 1 and a.stats["links"] == 1
    assert [i.id for i in a.issues if i.severity in ("error", "warning")] == []
    assert a.keywords[0]["term"] in ("solar", "panels", "money")


def test_markdown_problems():
    a = audit_markdown("## No title\n\n#### Deep\n\n![](x.png) Short text with no links and not much else here.")
    assert ids(a) >= {"h1-missing", "heading-skip", "img-alt-missing", "thin-content", "no-links"}


def test_code_blocks_and_citations_do_not_count_as_words():
    a = audit_markdown("# T\n\n```\n" + "word " * 500 + "\n```\n\nShort [S1][S2].")
    assert a.stats["words"] < 10


def test_long_sentences_are_flagged():
    long = ("This sentence just keeps going " * 12).strip() + ". "
    assert "long-sentences" in ids(audit_markdown("# A title that is about right in size ok\n\n" + long * 6))


def test_keyword_missing_from_title_is_flagged():
    body = "# A completely different headline for readers\n\n" + "Batteries store energy. Batteries are heavy. " * 30
    assert "keyword-title" in ids(audit_markdown(body))


def test_top_terms_ignores_stopwords_numbers_and_rare_words():
    t = top_terms("solar solar solar panel panel the the the 2026 2026 once")
    assert [x["term"] for x in t] == ["solar", "panel"]


# ---- suggestions
def test_suggest_meta_cuts_cleanly():
    s = suggest_meta("A" * 20 + " " + "word " * 30, "First sentence is here. " + "Another sentence follows with more detail. " * 10)
    assert len(s["title"]) <= 61 and s["title"].endswith("…")
    assert 70 <= len(s["meta_description"]) <= 160 and not s["meta_description"].endswith(" ")


def test_suggest_meta_strips_markdown_and_citations():
    s = suggest_meta("T", "# Head\n\n**Bold** claim with a [link](http://x.y) and cite [S1]. Second sentence here for length to pass the minimum easily.")
    assert "[S1]" not in s["meta_description"] and "http" not in s["meta_description"] and "**" not in s["meta_description"]
