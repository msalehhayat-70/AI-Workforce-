"""Developer agent ke code ki *syntax* jaanch. Code KABHI chalaya nahi jata (na import, na exec): sirf parse hota hai.

Status: passed | failed | unchecked. `unchecked` ka matlab is zaban ka koi parser nahi, ye "theek hai" nahi hai.
JS ke liye `node --check` (sirf parse) agar node maujood ho, warna bracket/string/comment balance ("basic")."""
from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

MAX_FILE_CHARS = 40_000
MAX_FILES = 6
EXTENSIONS = {
    ".py": "python", ".json": "json", ".html": "html", ".htm": "html", ".css": "css", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".jsx": "javascript", ".md": "markdown", ".txt": "text", ".sql": "sql", ".sh": "shell", ".yml": "yaml", ".yaml": "yaml",
}
_SEG = re.compile(r"^[A-Za-z0-9._-]+$")
VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())


@dataclass
class CheckResult:
    status: str
    tool: str
    errors: list[str] = field(default_factory=list)

    def public(self) -> dict[str, object]:
        return {"status": self.status, "tool": self.tool, "errors": self.errors[:5]}


def safe_path(path: object) -> str | None:
    """Sirf saada relative path, allowed extension ke saath. Kuch bhi shak wala -> None."""
    if not isinstance(path, str) or not path or len(path) > 80 or "\x00" in path or "\\" in path or path.startswith("/"):
        return None
    parts = path.split("/")
    if len(parts) > 4 or any(p in ("", ".", "..") or not _SEG.match(p) or p.startswith(".") for p in parts):
        return None
    return path if Path(parts[-1]).suffix.lower() in EXTENSIONS else None


def language_of(path: str) -> str:
    return EXTENSIONS.get(Path(path).suffix.lower(), "text")


def _python(src: str) -> CheckResult:
    try:
        ast.parse(src)
    except SyntaxError as exc:
        return CheckResult("failed", "python ast", [f"line {exc.lineno}: {exc.msg}"])
    except (ValueError, RecursionError) as exc:
        return CheckResult("failed", "python ast", [str(exc)[:120]])
    return CheckResult("passed", "python ast")


def _json(src: str) -> CheckResult:
    try:
        json.loads(src)
    except json.JSONDecodeError as exc:
        return CheckResult("failed", "json", [f"line {exc.lineno}: {exc.msg}"])
    return CheckResult("passed", "json")


# HTML mein in tags ka end tag likhna zaroori nahi; unka na band hona ghalti nahi.
OPTIONAL_END = ("html", "body", "head", "li", "p", "tr", "td", "th", "dt", "dd", "option", "thead", "tbody", "tfoot")


class _Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        pass

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID:
            return
        if tag in self.stack:
            while self.stack and self.stack[-1] != tag:
                open_tag = self.stack.pop()
                if open_tag not in OPTIONAL_END:
                    self.errors.append(f"line {self.getpos()[0]}: <{open_tag}> is not closed before </{tag}>")
            self.stack.pop()
        else:
            self.errors.append(f"line {self.getpos()[0]}: </{tag}> has no matching opening tag")


def _html(src: str) -> CheckResult:
    p = _Tags()
    p.feed(src)
    p.close()
    errors = p.errors + [f"<{t}> is never closed" for t in p.stack if t not in OPTIONAL_END]
    return CheckResult("failed" if errors else "passed", "html structure", errors)


def _balance(src: str, tool: str, *, line_comments: bool = True, quotes: str = "'\"`") -> CheckResult:
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[tuple[str, int]] = []
    i, line, n = 0, 1, len(src)
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
        elif line_comments and src.startswith("//", i):
            while i < n and src[i] != "\n":
                i += 1
            continue
        elif src.startswith("/*", i):
            end = src.find("*/", i + 2)
            if end == -1:
                return CheckResult("failed", tool, [f"line {line}: comment is never closed"])
            line += src.count("\n", i, end)
            i = end + 2
            continue
        elif c in quotes:
            q, start = c, line
            i += 1
            while i < n and src[i] != q:
                if src[i] == "\\":
                    i += 1
                if i < n and src[i] == "\n":
                    line += 1
                    if q != "`":
                        return CheckResult("failed", tool, [f"line {start}: string is not closed"])
                i += 1
            if i >= n:
                return CheckResult("failed", tool, [f"line {start}: string is never closed"])
        elif c in "([{":
            stack.append((c, line))
        elif c in pairs:
            if not stack or stack[-1][0] != pairs[c]:
                return CheckResult("failed", tool, [f"line {line}: unexpected '{c}'"])
            stack.pop()
        i += 1
    if stack:
        return CheckResult("failed", tool, [f"line {stack[-1][1]}: '{stack[-1][0]}' is never closed"])
    return CheckResult("passed", tool)


def _javascript(src: str) -> CheckResult:
    node = shutil.which("node")
    if node:
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "check.js"
            f.write_text(src, encoding="utf-8")
            try:
                r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True, timeout=10, cwd=d)
            except (subprocess.TimeoutExpired, OSError):
                return _balance(src, "bracket balance (node failed)")
        if r.returncode == 0:
            return CheckResult("passed", "node --check")
        msg = [ln.strip() for ln in r.stderr.splitlines() if "SyntaxError" in ln]
        return CheckResult("failed", "node --check", msg[:1] or ["syntax error"])
    return _balance(src, "bracket balance (node not found)")


def check(path: str, content: str) -> CheckResult:
    lang = language_of(path)
    if lang == "python":
        return _python(content)
    if lang == "json":
        return _json(content)
    if lang == "html":
        return _html(content)
    if lang == "css":
        return _balance(content, "css brace balance", line_comments=False, quotes="'\"")
    if lang == "javascript":
        return _javascript(content)
    if lang == "typescript":
        return _balance(content, "bracket balance (no TypeScript parser)")
    return CheckResult("unchecked", "none")
