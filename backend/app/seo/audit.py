"""SEO audit: sab kuch code mein, koi model nahi. HTML page ya Markdown draft par chalta hai.

Har issue ek `Issue` hai (id, severity, message, fix). Score = 100 - 15 (error) - 7 (warning) - 2 (info), kam se kam 0.
Matlab ek hi page ka score hamesha wahi aata hai: test mein fixture page ke saath exact issues check hote hain."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

MAX_INPUT_CHARS = 500_000
TITLE_MIN, TITLE_MAX = 30, 60
DESC_MIN, DESC_MAX = 70, 160
THIN_WORDS = 300
LONG_SENTENCE = 25
LONG_PARAGRAPH = 150
PENALTY = {"error": 15, "warning": 7, "info": 2}

STOPWORDS = frozenset(
    "about above after again also another because been before being between both cannot could does doing down during each from further have having here "
    "into just more most much only other over same should since some such than that their them then there these they this those through under until very "
    "what when where which while will with would your yours you the and for are but not all any can had her was one our out has his how its may new now "
    "see two who did get use used using make made".split()
)


@dataclass
class Issue:
    id: str
    severity: str  # error | warning | info
    message: str
    fix: str

    def public(self) -> dict[str, str]:
        return {"id": self.id, "severity": self.severity, "message": self.message, "fix": self.fix}


@dataclass
class Audit:
    kind: str  # html | markdown
    title: str
    issues: list[Issue] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
    keywords: list[dict[str, Any]] = field(default_factory=list)

    @property
    def score(self) -> int:
        return max(0, 100 - sum(PENALTY[i.severity] for i in self.issues))


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9À-ɏ؀-ۿ'’-]+", text)


def top_terms(text: str, n: int = 5) -> list[dict[str, Any]]:
    counts = Counter(w.lower().strip("'’-") for w in _words(text))
    out = [{"term": t, "count": c} for t, c in counts.most_common(60) if len(t) >= 4 and t not in STOPWORDS and not t.isdigit() and c >= 2]
    return out[:n]


def _cut(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0] or text[:limit]
    return cut.rstrip(" ,;:-–—") + "…" if len(cut) < len(text) else cut


# ------------------------------------------------------------------ HTML
class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.title = ""
        self.meta: dict[str, str] = {}
        self.canonical = ""
        self.headings: list[tuple[int, str]] = []
        self.images: list[dict[str, Any]] = []
        self.links: list[str] = []
        self.words = 0
        self._in_title = False
        self._head: int | None = None
        self._head_text: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        has = {k.lower() for k, _ in attrs}
        if tag == "html":
            self.lang = a.get("lang", "").strip()
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key and "content" in has:
                self.meta.setdefault(key, a.get("content", "").strip())
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonical = a.get("href", "").strip()
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._head, self._head_text = int(tag[1]), []
        elif tag == "img":
            self.images.append({"src": a.get("src", ""), "has_alt": "alt" in has, "alt": a.get("alt", "").strip()})
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"].strip())
        elif tag in ("script", "style", "noscript", "template"):
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self._head is not None:
            self.headings.append((self._head, " ".join("".join(self._head_text).split())))
            self._head = None
        elif tag in ("script", "style", "noscript", "template") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        if self._skip:
            return
        if self._head is not None:
            self._head_text.append(data)
        if not self._in_title:
            self.words += len(_words(data))


def _is_external(href: str) -> bool:
    return bool(re.match(r"(?i)^(https?:)?//", href))


def audit_html(html: str) -> Audit:
    html = html[:MAX_INPUT_CHARS]
    p = _Page()
    p.feed(html)
    p.close()
    title = " ".join(p.title.split())
    desc = p.meta.get("description", "")
    a = Audit("html", title)
    add = lambda *x: a.issues.append(Issue(*x))  # noqa: E731
    if not title:
        add("title-missing", "error", "The page has no <title>.", "Add a unique <title> of 30 to 60 characters that names the topic.")
    elif len(title) < TITLE_MIN:
        add("title-short", "warning", f"The title is only {len(title)} characters.", "Use 30 to 60 characters so it uses the space in search results.")
    elif len(title) > TITLE_MAX:
        add("title-long", "warning", f"The title is {len(title)} characters and may be cut off in search results.", "Shorten it to 60 characters or fewer.")
    if not desc:
        add("description-missing", "error", "The page has no meta description.", "Add <meta name=\"description\" content=\"...\"> of 70 to 160 characters.")
    elif len(desc) < DESC_MIN:
        add("description-short", "warning", f"The meta description is only {len(desc)} characters.", "Write 70 to 160 characters that say what the page offers.")
    elif len(desc) > DESC_MAX:
        add("description-long", "warning", f"The meta description is {len(desc)} characters and may be cut off.", "Shorten it to 160 characters or fewer.")
    h1 = [t for lvl, t in p.headings if lvl == 1]
    if not h1:
        add("h1-missing", "error", "The page has no <h1> heading.", "Add exactly one <h1> that states the main topic.")
    elif len(h1) > 1:
        add("h1-multiple", "warning", f"The page has {len(h1)} <h1> headings.", "Keep one <h1> and make the others <h2> or lower.")
    prev = 0
    for lvl, text in p.headings:
        if prev and lvl > prev + 1:
            add("heading-skip", "warning", f"Heading level jumps from h{prev} to h{lvl} (\"{_cut(text, 40)}\").", "Do not skip levels; use h2 after h1, h3 after h2.")
            break
        prev = lvl
    missing = sum(1 for i in p.images if not i["has_alt"])
    if missing:
        add("img-alt-missing", "error", f"{missing} of {len(p.images)} image(s) have no alt attribute.", "Add a short alt text describing each image (alt=\"\" only for pure decoration).")
    if not p.lang:
        add("lang-missing", "warning", "The <html> tag has no lang attribute.", "Add lang=\"en\" (or the page language) to <html>.")
    if "viewport" not in p.meta:
        add("viewport-missing", "error", "The page has no viewport meta tag, so it is not mobile friendly.", "Add <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">.")
    if "noindex" in p.meta.get("robots", "").lower():
        add("noindex", "warning", "The robots meta tag contains noindex: search engines will not list this page.", "Remove noindex if the page should appear in search.")
    if not p.canonical:
        add("canonical-missing", "info", "The page has no canonical link.", "Add <link rel=\"canonical\" href=\"...\"> to avoid duplicate-content problems.")
    if p.words < THIN_WORDS:
        add("thin-content", "warning", f"The page has only {p.words} words of text.", f"Aim for at least {THIN_WORDS} words of useful content.")
    internal = sum(1 for h in p.links if not _is_external(h) and not h.startswith(("#", "mailto:", "tel:", "javascript:")))
    if internal == 0:
        add("no-internal-links", "info", "The page links to no other page of the same site.", "Link to related pages so visitors and crawlers can move on.")
    if "og:title" not in p.meta or "og:description" not in p.meta:
        add("og-missing", "info", "Open Graph tags (og:title, og:description) are missing.", "Add them so shared links show a proper preview.")
    a.stats = {
        "title_length": len(title), "description_length": len(desc), "h1_count": len(h1), "headings": len(p.headings), "images": len(p.images),
        "images_without_alt": missing, "links": len(p.links), "internal_links": internal, "words": p.words, "lang": p.lang,
    }
    a.keywords = top_terms(re.sub(r"<[^>]+>", " ", html))
    _keyword_checks(a, title, h1[0] if h1 else "", re.sub(r"<[^>]+>", " ", html))
    return a


# -------------------------------------------------------------- Markdown
_FENCE = re.compile(r"```.*?```", re.S)
_IMG = re.compile(r"!\[([^\]]*)\]\(([^)\s]*)[^)]*\)")
_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)[^)]*\)")


def _plain(md: str) -> str:
    text = _FENCE.sub(" ", md)
    text = _IMG.sub(" ", text)
    text = _LINK.sub(r"\1", text)
    text = re.sub(r"\[S\d+\]", "", text)
    text = re.sub(r"^[#>\-\*\d\.\)\s]+", "", text, flags=re.M)
    return re.sub(r"[*_`~]", "", text)


def audit_markdown(md: str) -> Audit:
    md = md[:MAX_INPUT_CHARS]
    body = _FENCE.sub(" ", md)
    heads = [(len(m.group(1)), m.group(2).strip()) for m in re.finditer(r"^(#{1,6})\s+(.+?)\s*#*\s*$", body, re.M)]
    h1 = [t for lvl, t in heads if lvl == 1]
    title = h1[0] if h1 else ""
    a = Audit("markdown", title)
    add = lambda *x: a.issues.append(Issue(*x))  # noqa: E731
    if not h1:
        add("h1-missing", "error", "The draft has no '# Title' heading.", "Start with one '# ' title that states the main topic.")
    elif len(h1) > 1:
        add("h1-multiple", "warning", f"The draft has {len(h1)} top-level headings.", "Keep one '# ' title and use '## ' for sections.")
    if title and not TITLE_MIN <= len(title) <= TITLE_MAX:
        add("title-length", "warning", f"The title is {len(title)} characters (best: {TITLE_MIN} to {TITLE_MAX}).", "Rewrite the title to fit, so it also works as the page title.")
    prev = 0
    for lvl, text in heads:
        if prev and lvl > prev + 1:
            add("heading-skip", "warning", f"Heading level jumps from h{prev} to h{lvl} (\"{_cut(text, 40)}\").", "Do not skip levels.")
            break
        prev = lvl
    if not any(lvl == 2 for lvl, _ in heads):
        add("no-sections", "info", "The draft has no '## ' section headings.", "Split the text into sections so readers and search engines can scan it.")
    imgs = _IMG.findall(body)
    missing = sum(1 for alt, _ in imgs if not alt.strip())
    if missing:
        add("img-alt-missing", "error", f"{missing} of {len(imgs)} image(s) have no alt text.", "Describe each image inside the square brackets.")
    plain = _plain(md)
    words = _words(plain)
    if len(words) < THIN_WORDS:
        add("thin-content", "warning", f"The draft has only {len(words)} words.", f"Aim for at least {THIN_WORDS} words if it should rank for a topic.")
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", plain) if len(_words(s)) >= 3]
    avg = round(sum(len(_words(s)) for s in sentences) / len(sentences), 1) if sentences else 0.0
    if avg > LONG_SENTENCE:
        add("long-sentences", "warning", f"Sentences average {avg} words, which is hard to read.", f"Split long sentences; aim for under {LONG_SENTENCE} words on average.")
    paras = [p for p in re.split(r"\n\s*\n", plain) if p.strip()]
    long_paras = sum(1 for p in paras if len(_words(p)) > LONG_PARAGRAPH)
    if long_paras:
        add("long-paragraphs", "info", f"{long_paras} paragraph(s) are longer than {LONG_PARAGRAPH} words.", "Break them up.")
    links = _LINK.findall(body)
    if not links:
        add("no-links", "info", "The draft has no links.", "Link to sources or related pages where it helps the reader.")
    a.stats = {
        "title_length": len(title), "h1_count": len(h1), "headings": len(heads), "images": len(imgs), "images_without_alt": missing,
        "links": len(links), "words": len(words), "avg_sentence_words": avg, "sentences": len(sentences),
    }
    a.keywords = top_terms(plain)
    _keyword_checks(a, title, title, plain)
    return a


def _keyword_checks(a: Audit, title: str, h1: str, text: str) -> None:
    if not a.keywords:
        return
    main = a.keywords[0]["term"]
    if title and main not in title.lower():
        a.issues.append(Issue("keyword-title", "warning", f"The most used term \"{main}\" is not in the title.", f"Work \"{main}\" into the title if it is the topic."))
    if h1 and h1 != title and main not in h1.lower():
        a.issues.append(Issue("keyword-h1", "info", f"The most used term \"{main}\" is not in the h1.", "Consider using it in the main heading."))
    first = " ".join(_words(text)[:100]).lower()
    if main not in first:
        a.issues.append(Issue("keyword-intro", "info", f"\"{main}\" does not appear in the first 100 words.", "Mention the main topic early."))


# ------------------------------------------------------------ suggestions
def suggest_meta(title: str, text: str) -> dict[str, str]:
    """Code se: title ko 60 par, pehle jumlon se description ko 155 par kaat kar."""
    plain = " ".join(_plain(text).split())
    first = re.split(r"(?<=[.!?])\s+", plain)
    desc = ""
    for s in first:
        if len(desc) + len(s) + 1 > 155:
            break
        desc = f"{desc} {s}".strip()
    if len(desc) < DESC_MIN:
        desc = _cut(plain, 155)
    return {"title": _cut(title, TITLE_MAX), "meta_description": desc}


def looks_like_html(text: str) -> bool:
    return bool(re.search(r"(?i)<!doctype html|<html[\s>]|<head[\s>]|<body[\s>]", text))
