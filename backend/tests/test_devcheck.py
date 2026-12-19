"""Developer agent ki syntax jaanch: sirf parse, kabhi execute nahi."""
import os
import shutil

import pytest

from app.devcheck import syntax
from app.devcheck.syntax import MAX_FILE_CHARS, check, language_of, safe_path

HAS_NODE = shutil.which("node") is not None


@pytest.mark.parametrize("p", ["app.py", "src/main.py", "a/b/c/index.html", "style.css", "data.json", "x_y-z.v2.js", "README.md", "comp.tsx"])
def test_safe_paths_pass(p):
    assert safe_path(p) == p


@pytest.mark.parametrize("p", ["", "/etc/passwd", "../x.py", "a/../b.py", "a//b.py", "a\\b.py", ".env", "a/.hidden.py", "x.exe", "noext", "x.py\x00.txt", "a/b/c/d/e.py", "a" * 90 + ".py", 5, None, ["a.py"], "sp ace.py", "x.PY.sh;rm", "dir/"])
def test_unsafe_paths_are_refused(p):
    assert safe_path(p) is None


def test_language_of():
    assert [language_of(p) for p in ("a.py", "b.TSX", "c.htm", "d.unknown", "e.mjs")] == ["python", "typescript", "html", "text", "javascript"]


# ---- python
def test_python_good_and_bad_with_line_number():
    assert check("a.py", "def f(x):\n    return x + 1\n").status == "passed"
    r = check("a.py", "x = 1\ndef f(:\n    pass\n")
    assert r.status == "failed" and r.tool == "python ast" and r.errors[0].startswith("line 2:")


def test_python_unusual_input_does_not_crash():
    assert check("a.py", "\x00").status == "failed"
    assert check("a.py", "(" * 5000).status == "failed"


def test_checking_never_executes_the_code(tmp_path):
    marker = tmp_path / "ran"
    src = f"open({str(marker)!r}, 'w').write('x')\nimport os; os.system('touch {marker.as_posix()}')\n1/0\nraise SystemExit(3)\n"
    assert check("evil.py", src).status == "passed"  # sirf syntax theek hai
    assert not marker.exists()
    if HAS_NODE:
        js = f"require('fs').writeFileSync({str(marker)!r}, 'x'); process.exit(2);"
        assert check("evil.js", js).status == "passed"
        assert not marker.exists()


# ---- json / html / css
def test_json():
    assert check("a.json", '{"a": [1, 2, {"b": null}]}').status == "passed"
    r = check("a.json", '{"a": 1,}')
    assert r.status == "failed" and "line 1" in r.errors[0]


@pytest.mark.parametrize(
    "html, ok",
    [
        ("<!doctype html><html><head><title>t</title></head><body><p>x<br><img src=a><ul><li>a<li>b</ul></body></html>", True),
        ("<div><span>x</span></div>", True),
        ("<div><span>x</div>", False),
        ("<div>x", False),
        ("x</div>", False),
        ("<p>a</p></p>", False),
        ("<svg><path d='x'/></svg>", True),
    ],
)
def test_html_structure(html, ok):
    assert (check("a.html", html).status == "passed") is ok


def test_css():
    assert check("a.css", "a { color: red; }\n/* { */ .b::after { content: '}'; }").status == "passed"
    assert check("a.css", "a { color: red;").status == "failed"
    assert check("a.css", "a { } }").status == "failed"
    assert check("a.css", "/* never closed a {}").status == "failed"


# ---- js / bracket balance
@pytest.mark.skipif(not HAS_NODE, reason="node maujood nahi")
def test_javascript_uses_node_check():
    ok = check("a.js", "const f = (a) => { return a * 2 };\nconsole.log(f(2));")
    assert ok.status == "passed" and ok.tool == "node --check"
    bad = check("a.js", "const x = ;")
    assert bad.status == "failed" and bad.tool == "node --check" and "SyntaxError" in bad.errors[0]


def test_javascript_falls_back_to_bracket_balance_without_node(monkeypatch):
    monkeypatch.setattr(syntax.shutil, "which", lambda name: None)
    ok = check("a.js", "function f() { return [1, 2, (3)]; }")
    assert ok.status == "passed" and "node not found" in ok.tool
    assert check("a.js", "function f() { return [1, 2; }").status == "failed"


@pytest.mark.parametrize(
    "src, ok",
    [
        ("const a = { b: [1, (2)] };", True),
        ("const s = '}{)(' + \"]\";", True),
        ("// ) ( unbalanced in comment\nconst a = 1;", True),
        ("/* ( */ const a = (1);", True),
        ("const t = `a\n${b}\n(`;", True),
        ("const a = (1;", False),
        ("const a = 1);", False),
        ("const a = 'abc;\nconst b = 1;", False),
        ("const t = `never closed", False),
        ("/* never closed", False),
        ("if (a) { b(", False),
    ],
)
def test_bracket_balance_scanner(src, ok):
    assert (syntax._balance(src, "t").status == "passed") is ok


def test_typescript_is_checked_basic_only_and_says_so():
    r = check("a.ts", "const a: number[] = [1, 2];")
    assert r.status == "passed" and "no TypeScript parser" in r.tool
    assert check("a.tsx", "const a = <div>{[</div>;").status == "failed"


def test_unknown_languages_are_unchecked_not_passed():
    for p in ("README.md", "notes.txt", "q.sql", "run.sh", "c.yml"):
        r = check(p, "anything (")
        assert r.status == "unchecked" and r.tool == "none"


def test_public_form_is_small():
    r = check("a.py", "\n".join(f"x{i} = (" for i in range(20)))
    assert len(r.public()["errors"]) <= 5 and set(r.public()) == {"status", "tool", "errors"}


def test_limits_are_sane():
    assert MAX_FILE_CHARS == 40_000 and syntax.MAX_FILES == 6 and os.name  # noqa
