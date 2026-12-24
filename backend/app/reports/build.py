"""Task ke saved data se report ka dhancha (pure function). Sab text untrusted maana jata hai: saaf kiya aur hadd mein rakha jata hai.
Simulated (nakli) hissay saaf likhe jate hain; kabhi asli ki tarah nahi dikhaye jate.
Report English-only hai: _s aur _prose har text ko saaf karte hain, source code alag raaste (_code) se jata hai."""
import re
from contextvars import ContextVar
from datetime import datetime
from typing import Any

from app.reports.blocks import (
    MAX_BLOCKS, MAX_CODE_LINES, MAX_TABLE_ROWS, MAX_TOTAL_CHARS, Block, Bullets, Code, Heading, Note, Para, Pairs, ReportDoc, Table,
    clean_text, code_text, slug, to_english,
)

AGENT_TITLES = {
    "manager": "Planning", "research": "Research", "data_analyst": "Data analysis", "content": "Written draft",
    "seo": "SEO audit", "developer": "Code", "qa": "Quality review",
}
STATUS_TEXT = {
    "completed": "Completed", "needs_review": "Needs your review", "waiting_approval": "Waiting for approval",
    "failed": "Failed", "cancelled": "Cancelled",
}
SAMPLE_WARNING = (
    "This report contains simulated sample content. Parts marked \"Simulated\" were not produced by a real AI agent or real data, "
    "and must not be used as a real analysis."
)


MAX_RAW = 200_000  # safai se pehle ki hadd (kisi bhi ek field ke liye)
REMOVED = "[Non-English text removed]"
REMOVED_NOTE = "This report is English-only. Some text or symbols in other scripts were removed. The original text is still saved with the task."
ESCAPED_NOTE = "This code contains characters that the report cannot show. They appear as \\u escape codes. Copy the original code from the task page."

_removed: ContextVar[list[bool] | None] = ContextVar("report_removed", default=None)  # ek report ke dauran: kya kuch hataya gaya


def _prose(text: str) -> str:
    out, lost = to_english(text)
    seen = _removed.get()
    if lost and seen is not None:
        seen.append(True)
    return out


def _s(v: Any, limit: int = 2000) -> str:
    """Pehle safai, phir hadd: hataya gaya text hadd mein nahi gina jata."""
    return clean_text(_prose(clean_text(v, MAX_RAW, keep_newlines=False)), limit, keep_newlines=False)


def _url(v: Any) -> str:
    """Asli address ki hadd 300. Percent-encoding use lamba karti hai; 900 se upar table ki row ek safhe mein nahi aati aur PDF fail hoti hai."""
    return clean_text(_prose(clean_text(v, 300, keep_newlines=False)), 900, keep_newlines=False)


def _cell(v: Any, limit: int = 2000) -> str:
    """_s, magar jis khane ka poora text hat jaye wahan khali jagah ke bajaye saaf likha hota hai."""
    return _s(v, limit) or (REMOVED if to_english(clean_text(v, MAX_RAW, keep_newlines=False))[1] else "")


def _code(lines: list[str]) -> list[Block]:
    more = f"\n\u2026 {len(lines) - MAX_CODE_LINES} more lines not shown" if len(lines) > MAX_CODE_LINES else ""
    text, escaped = code_text("\n".join(lines[:MAX_CODE_LINES]))
    return [Code(text + more), *([Note(ESCAPED_NOTE)] if escaped else [])]


def _date(v: Any) -> str:
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M UTC")
    if isinstance(v, str) and v:
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M UTC")
        except ValueError:
            return _s(v, 40)
    return ""


_FENCE = re.compile(r"^```")
_HEAD = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^\s*(?:[-*+]|(\d{1,3})[.)])\s+(.*)$")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def _inline(text: str) -> str:
    t = _LINK.sub(r"\1 (\2)", text)
    t = re.sub(r"(\*\*|__)(.+?)\1", r"\2", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", t)
    return t.replace("`", "")


def markdown_blocks(text: str, base_level: int = 3) -> list[Block]:
    """Markdown ka chhota hissa: headings, bullets/numbered, code fences, paragraphs. Baqi sab saada text."""
    out: list[Block] = []
    para: list[str] = []
    bullets: list[str] = []
    code: list[str] | None = None

    def flush() -> None:
        nonlocal para, bullets
        if para:
            joined = _prose(_inline(" ".join(p.strip() for p in para)))
            if joined:
                out.append(Para(joined))
            para = []
        if bullets:
            out.append(Bullets(bullets))
            bullets = []

    for raw in clean_text(text, MAX_RAW).split("\n"):
        if code is not None:
            if _FENCE.match(raw.strip()):
                out.extend(_code(code))
                code = None
            else:
                code.append(raw)
            continue
        if _FENCE.match(raw.strip()):
            flush()
            code = []
            continue
        if not raw.strip():
            flush()
            continue
        m = _HEAD.match(raw)
        if m:
            flush()
            head = _prose(_inline(m.group(2)))
            if head:
                out.append(Heading(head, min(3, max(1, base_level + len(m.group(1)) - 2))))
            continue
        b = _BULLET.match(raw)
        if b:
            if para:
                flush()
            item = _prose(_inline(b.group(2)))
            if item:
                bullets.append((f"{b.group(1)}. " if b.group(1) else "") + item)  # numbered list ka number bacha rehta hai
            continue
        if bullets:
            flush()
        para.append(raw)
    if code is not None:
        out.extend(_code(code))
    flush()
    return out


def _para(v: Any, limit: int) -> list[Block]:
    text = _cell(v, limit)
    return [Para(text)] if text else []


def _simulated(out: Any) -> bool:
    return isinstance(out, dict) and out.get("simulated") is True


def _sources_table(sources: Any) -> list[Block]:
    rows = [[_s(s.get("id"), 12), _cell(s.get("title"), 200), _url(s.get("url"))] for s in sources if isinstance(s, dict)][:MAX_TABLE_ROWS] if isinstance(sources, list) else []
    return [Heading("Sources", 3), Table(["Id", "Title", "Address"], rows)] if rows else []


def _research(out: dict[str, Any]) -> list[Block]:
    b: list[Block] = []
    if isinstance(out.get("summary"), str):
        b += _para(out["summary"], 4000)
    findings = [f for f in out.get("findings", []) if isinstance(f, dict) and isinstance(f.get("claim"), str)] if isinstance(out.get("findings"), list) else []
    if findings:
        b += [Heading("Findings", 3), Bullets([_cell(f["claim"], 600) + (f" [{', '.join(_s(x, 8) for x in f['sources'][:6])}]" if isinstance(f.get("sources"), list) and f["sources"] else "") for f in findings[:20]])]
    if isinstance(out.get("gaps"), list) and out["gaps"]:
        b += [Heading("What could not be confirmed", 3), Bullets([_cell(g, 400) for g in out["gaps"][:10]])]
    return b + _sources_table(out.get("sources"))


def _content(out: dict[str, Any]) -> list[Block]:
    b: list[Block] = []
    if isinstance(out.get("title"), str) and (head := _s(out["title"], 200)):
        b.append(Heading(head, 2))
    if isinstance(out.get("body"), str):
        b += markdown_blocks(out["body"])
    qa = out.get("qa")
    if isinstance(qa, dict):
        verdict = "passed" if qa.get("verdict") == "pass" else "did not pass"
        b.append(Pairs([("Quality review", f"{verdict}, score {_s(qa.get('score'), 8)} out of 100"), ("Revisions", _s(out.get("revisions"), 4))]))
        if qa.get("verdict") != "pass":
            b.append(Note("The quality check did not pass after the allowed revisions. Read this draft carefully before using it.", "warning"))
    return b + _sources_table(out.get("sources"))


def _analyst(out: dict[str, Any]) -> list[Block]:
    b: list[Block] = []
    ds = out.get("dataset")
    if isinstance(ds, dict):
        b.append(Pairs([("File", _cell(ds.get("filename"), 120)), ("Rows", _s(ds.get("rows"), 12)), ("Columns", _s(ds.get("columns"), 8))]))
    if isinstance(out.get("summary"), str):
        b += _para(out["summary"], 3000)
    if isinstance(out.get("insights"), list):
        items = [_cell(i.get("text"), 500) for i in out["insights"] if isinstance(i, dict) and isinstance(i.get("text"), str)][:10]
        if items:
            b += [Heading("Insights", 3), Bullets(items)]
    if isinstance(out.get("facts"), list):
        items = [f"{_s(f.get('id'), 8)}: {_cell(f.get('text'), 400)}" for f in out["facts"] if isinstance(f, dict) and isinstance(f.get("text"), str)][:20]
        if items:
            b += [Heading("Numbers calculated from the data", 3), Bullets(items)]
    for c in (out.get("charts") if isinstance(out.get("charts"), list) else [])[:6]:
        if isinstance(c, dict) and isinstance(c.get("data"), list):
            rows = [[_cell(p.get("label"), 80), _s(p.get("value"), 24)] for p in c["data"] if isinstance(p, dict)][:MAX_TABLE_ROWS]
            if rows:
                b += [Heading(_s(c.get("title"), 120) or "Chart data", 3), Table([_s(c.get("x_label"), 40) or "Label", _s(c.get("y_label"), 40) or "Value"], rows)]
    if isinstance(out.get("notes"), list) and out["notes"]:
        b.append(Bullets([_cell(n, 400) for n in out["notes"][:5]]))
    return b


def _seo(out: dict[str, Any]) -> list[Block]:
    b: list[Block] = [Pairs([("Score", f"{_s(out.get('score'), 6)} out of 100"), ("Checked", _s(out.get("target"), 40))])]
    issues = [i for i in out.get("issues", []) if isinstance(i, dict)] if isinstance(out.get("issues"), list) else []
    if issues:
        b += [Heading("Issues", 3), Table(["Severity", "Issue", "How to fix"], [[_s(i.get("severity"), 12).capitalize(), _cell(i.get("message"), 300), _cell(i.get("fix"), 300)] for i in issues[:MAX_TABLE_ROWS]])]
    else:
        b.append(Para("No issues found by the automatic checks."))
    sug = out.get("suggestions")
    if isinstance(sug, dict):
        pairs = [(_s(k, 60).replace("_", " ").capitalize() or "Suggestion", ", ".join(_cell(x, 60) for x in v[:8]) if isinstance(v, list) else _cell(v, 300)) for k, v in sug.items() if isinstance(k, str) and isinstance(v, (str, list)) and v]
        if pairs:
            b += [Heading("Suggestions", 3), Pairs(pairs[:8])]
    elif isinstance(sug, list):
        b += [Heading("Suggestions", 3), Bullets([_cell(x, 300) for x in sug[:10]])]
    return b


def _developer(out: dict[str, Any]) -> list[Block]:
    b: list[Block] = [Note("This code was written by an AI model. It was checked for syntax but never run. Review it before using it.", "warning")]
    for f in (out.get("files") if isinstance(out.get("files"), list) else [])[:6]:
        if not isinstance(f, dict):
            continue
        check = f.get("check") if isinstance(f.get("check"), dict) else {}
        b.append(Heading(_cell(f.get("path"), 120), 3))
        if f.get("purpose"):
            b += _para(f["purpose"], 300)
        b.append(Para(f"Syntax check: {_s(check.get('status'), 20) or 'not checked'}" + (f" ({_cell(check.get('detail'), 200)})" if check.get("detail") else "")))
        b += _code(clean_text(f.get("content"), 40_000, strip="\n").split("\n"))  # pehli line ka indentation bhi bachta hai
    if isinstance(out.get("problems"), list) and out["problems"]:
        b += [Heading("Problems", 3), Bullets([_cell(p, 300) for p in out["problems"][:5]])]
    return b


def _generic(out: dict[str, Any]) -> list[Block]:
    return _para(out["summary"], 3000) if isinstance(out.get("summary"), str) else []


_BUILDERS = {"research": _research, "content": _content, "data_analyst": _analyst, "seo": _seo, "developer": _developer}


def build_report(task: dict[str, Any]) -> ReportDoc:
    """task: {title, request, status, created_at, completed_at, budget_usd, result, plan, steps:[{step_key, agent, status, output, error}], usage:{calls, cost_usd}}"""
    seen: list[bool] = []
    token = _removed.set(seen)
    try:
        return _build(task, seen)
    finally:
        _removed.reset(token)


def _build(task: dict[str, Any], seen: list[bool]) -> ReportDoc:
    title = _s(task.get("title"), 160) or "Task report"
    steps = [s for s in (task.get("steps") or []) if isinstance(s, dict)]
    plan = task.get("plan") if isinstance(task.get("plan"), dict) else {}
    order = [x.get("id") for x in plan.get("steps", []) if isinstance(x, dict)] if isinstance(plan.get("steps"), list) else []
    steps.sort(key=lambda s: order.index(s.get("step_key")) if s.get("step_key") in order else len(order))
    result = task.get("result") if isinstance(task.get("result"), dict) else {}
    any_sim = result.get("demo") is True or any(_simulated(s.get("output")) for s in steps)

    done = sum(1 for s in steps if s.get("status") == "completed")
    usage = task.get("usage") if isinstance(task.get("usage"), dict) else {}
    blocks: list[Block] = [Pairs([
        ("Status", STATUS_TEXT.get(str(task.get("status")), _s(task.get("status"), 30))),
        ("Created", _date(task.get("created_at"))),
        *([("Finished", _date(task.get("completed_at")))] if task.get("completed_at") else []),
        ("Steps", f"{done} of {len(steps)} finished"),
        ("AI cost", f"${float(usage.get('cost_usd', 0) or 0):.4f} ({int(usage.get('calls', 0) or 0)} calls)" if usage.get("calls") else "No AI calls"),
    ])]
    if any_sim:
        blocks.append(Note(SAMPLE_WARNING, "warning"))
    blocks += [Heading("Request", 1), Para(_cell(task.get("request"), 3000))]
    if isinstance(plan.get("goal"), str):
        blocks += [Heading("Goal", 1), Para(_cell(plan["goal"], 400))]
        if isinstance(plan.get("deliverable"), str) and plan["deliverable"].strip():
            blocks.append(Para("Deliverable: " + _cell(plan["deliverable"], 400)))

    for s in steps:
        agent = str(s.get("agent"))
        out = s.get("output") if isinstance(s.get("output"), dict) else None
        label = AGENT_TITLES.get(agent, _s(agent, 30).replace("_", " ").capitalize() or "Step")
        blocks.append(Heading(f"{label}" + (" (Simulated)" if _simulated(out) else ""), 1))
        if s.get("status") in ("failed", "skipped"):
            blocks.append(Note(("This step did not finish: " + _cell(s.get("error"), 300)) if s.get("error") else "This step did not finish.", "warning"))
            continue
        if out is None:
            blocks.append(Para("No output was saved for this step."))
            continue
        if _simulated(out):
            blocks.append(Note("No real agent ran for this step. This is placeholder output.", "warning"))
        blocks += _BUILDERS.get(agent, _generic)(out)

    total, kept, truncated = 0, [], False
    for blk in blocks:
        size = len(str(blk))
        if len(kept) >= MAX_BLOCKS or total + size > MAX_TOTAL_CHARS:
            truncated = True
            break
        total += size
        kept.append(blk)
    if truncated:
        kept.append(Note("This report was shortened because the task produced a very large amount of content.", "info"))
    if seen:
        kept.append(Note(REMOVED_NOTE, "info"))
    sub = "Simulated sample report" if any_sim else "Task report"
    return ReportDoc(title=title, subtitle=sub, blocks=kept, filename_stem=slug(title), truncated=truncated)
