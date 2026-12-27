"""Code ko padh kar (chalaye baghair) khatarnak aadaton ki jaanch. Ye tests har naye code par bhi lagte hain, is liye
koi aaiyanda commit 'eval', shell=True, f-string SQL ya be-auth route chupke se nahi la sakta."""
import ast
import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
FILES = sorted(p for p in APP.rglob("*.py") if "__pycache__" not in p.parts)

# Wo jagah jahan ye cheez jaan boojh kar hai (wajah ke saath). Naya izafa soch samajh kar hi hona chahiye.
RANDOM_OK = {"app/llm/gateway.py"}  # retry ke jitter ke liye; koi secret/token nahi
PUBLIC_ROUTES = {("auth.py", "register"), ("auth.py", "login"), ("auth.py", "refresh"), ("auth.py", "logout"),
                 ("health.py", "health"), ("health.py", "health_db")}


def rel(p: Path) -> str:
    return p.relative_to(BACKEND).as_posix()


def calls():
    for f in FILES:
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, ast.Call):
                yield f, n, ast.unparse(n.func)


def test_there_is_code_to_scan():
    assert len(FILES) > 60 and any(f.name == "auth_service.py" or f.name == "tokens.py" for f in FILES)


def test_no_dynamic_code_execution_or_unsafe_deserialisation():
    banned = {"eval", "exec", "compile", "__import__", "os.system", "os.popen", "pickle.load", "pickle.loads", "marshal.loads", "marshal.load"}
    found = [(rel(f), n.lineno, fn) for f, n, fn in calls() if fn in banned or fn.endswith("_create_unverified_context") or fn in ("yaml.load", "yaml.unsafe_load")]
    assert not found, found


def test_no_shell_true_and_no_disabled_tls_verification():
    found = []
    for f, n, fn in calls():
        for kw in n.keywords:
            if kw.arg == "shell" and ast.unparse(kw.value) != "False":
                found.append((rel(f), n.lineno, "shell"))
            if kw.arg in ("verify", "check_hostname") and ast.unparse(kw.value) == "False":
                found.append((rel(f), n.lineno, kw.arg))
    assert not found, found


def test_no_weak_hashes_or_insecure_random_for_secrets():
    found = [(rel(f), n.lineno, fn) for f, n, fn in calls()
             if fn.endswith((".md5", ".sha1")) or fn in ("md5", "sha1") or (fn.endswith("hashlib.new") and n.args and ast.unparse(n.args[0]).strip("'\"").lower() in ("md5", "sha1"))]
    for f in FILES:
        for n in ast.walk(ast.parse(f.read_text())):
            names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            if any(x.split(".")[0] in ("random", "pickle", "marshal", "telnetlib", "ftplib") for x in names) and not (rel(f) in RANDOM_OK):
                found.append((rel(f), n.lineno, "import"))
    assert not found, found


def test_sql_is_never_built_from_strings():
    """text(...) ko sirf constant ya naam milta hai; f-string, +, % ya .format() se bani SQL nahi."""
    found = []
    aliases = {"text"}  # `from sqlalchemy import text as t` se bhi bachna: alias bhi dekhte hain
    for f in FILES:
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("sqlalchemy"):
                aliases |= {a.asname for a in n.names if a.name == "text" and a.asname}
    for f, n, fn in calls():
        if fn in aliases and n.args and not isinstance(n.args[0], (ast.Name, ast.Attribute, ast.Constant)):
            found.append((rel(f), n.lineno, ast.unparse(n.args[0])[:60]))
        if fn.endswith(".execute") and n.args and isinstance(n.args[0], (ast.JoinedStr, ast.BinOp)):
            found.append((rel(f), n.lineno, "execute"))
        if fn == "text" and n.args and isinstance(n.args[0], ast.Constant) and re.search(r"\{\w*\}|%s", str(n.args[0].value)) and "%s" in str(n.args[0].value):
            found.append((rel(f), n.lineno, "placeholder-in-text"))
    assert not found, found
    for f in FILES:  # SQL ke constants mein bhi .format / f-string nahi
        if f.name == "sql.py":
            tree = ast.parse(f.read_text())
            for n in ast.walk(tree):
                if isinstance(n, ast.JoinedStr):
                    found.append((rel(f), n.lineno, "f-string in sql.py"))
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "format":
                    found.append((rel(f), n.lineno, ".format in sql.py"))
    assert not found, found


def test_every_route_needs_a_logged_in_user_except_the_public_ones():
    seen, unprotected = 0, []
    for f in sorted((APP / "api").glob("*.py")):
        src = f.read_text()
        router_level = "dependencies=" in src.split("APIRouter(")[1].split(")")[0] if "APIRouter(" in src else False
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for d in n.decorator_list:
                    if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and ast.unparse(d.func.value) == "router":
                        seen += 1
                        if "get_current_user" not in ast.unparse(n.args) and not router_level and (f.name, n.name) not in PUBLIC_ROUTES:
                            unprotected.append((f.name, n.name))
    assert seen >= 25, seen
    assert not unprotected, unprotected


def test_public_route_list_does_not_hide_a_protected_one():
    """PUBLIC_ROUTES mein wohi hon jo sach mein public hain: agar koi get_current_user lagata hai to list se hataya jaye."""
    for fname, func in PUBLIC_ROUTES:
        src = (APP / "api" / fname).read_text()
        m = re.search(rf"def {func}\((.*?)\) ->", src, re.S)
        assert m, (fname, func)
        assert "get_current_user" not in m.group(1), (fname, func)


def test_secret_like_settings_are_hidden_from_repr():
    src = (APP / "core" / "config.py").read_text()
    tree = ast.parse(src)
    redacted = set(re.findall(r'"(\w+)"', re.search(r"REDACTED_FIELDS\s*=\s*frozenset\(\{(.*?)\}\)", src, re.S).group(1)))
    fields = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.ClassDef) and n.name == "Settings":
            for s in n.body:
                if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name):
                    fields[s.target.id] = ast.unparse(s.annotation)
            assert any(isinstance(s, ast.FunctionDef) and s.name == "__repr_args__" for s in n.body)
    secretish = [k for k, ann in fields.items() if re.search(r"(secret|password|api_key|token)", k) and ann not in ("int", "float", "bool")]
    assert secretish
    for k in secretish:
        assert "SecretStr" in fields[k] or k in redacted, k
    assert {"jwt_secret", "database_url"} <= redacted


def test_auth_cookie_flags():
    src = (APP / "api" / "auth.py").read_text()
    block = src[src.index("response.set_cookie("): src.index(")\n\n\ndef _clear")]
    assert "httponly=True" in block and 'samesite="lax"' in block and "secure=settings.environment" in block and "path=" in block


def test_jwt_decode_pins_the_algorithm():
    src = (APP / "core" / "tokens.py").read_text()
    assert "algorithms=[ALGORITHM]" in src and 'ALGORITHM = "HS256"' in src and "options" in src
    assert "verify_signature" not in src.replace('"verify_signature": True', "")


def test_cors_is_not_a_wildcard_and_docs_are_off_in_production():
    src = (APP / "main.py").read_text()
    assert '"*"' not in src.split("CORSMiddleware,")[1].split(")")[0]
    assert "allow_credentials=True" in src and "docs_url=None if production" in src and "openapi_url=None if production" in src


def test_production_refuses_unsafe_settings():
    src = (APP / "core" / "config.py").read_text()
    for needle in ("DEV_JWT_SECRET", "AIW_CORS_ORIGINS", "AIW_DELIVERY_ALLOW_INSECURE_LOCALHOST", "AIW_RATE_LIMIT_ENABLED"):
        assert needle in src, needle


def test_middleware_stack_order_is_the_documented_one():
    """RateLimit sab se andar, SecurityHeaders sab se bahar, CORS rate limit se bahar (429 par bhi CORS headers)."""
    src = (APP / "main.py").read_text()
    order = [src.index(x) for x in ("add_middleware(RateLimitMiddleware", "add_middleware(BodyLimitMiddleware", "add_middleware(OriginCheckMiddleware",
                                    "add_middleware(\n        CORSMiddleware", "async def request_id_middleware", "add_middleware(SecurityHeadersMiddleware")]
    assert order == sorted(order)


def test_logging_never_formats_passwords_tokens_or_secrets():
    bad = []
    for f, n, fn in calls():
        if re.search(r"(?i)(log|logger|logging|getlogger\(.*?\))\.(debug|info|warning|error|exception|critical)$", fn):
            text = " ".join(ast.unparse(a) for a in n.args)
            if re.search(r"\b(password|passwd|secret|refresh_token|access_token|raw_token|authorization|api_key)\b", text, re.I) and not re.search(r"""^["'][^"']*["']$""", text):
                bad.append((rel(f), n.lineno, text[:80]))
    assert not bad, bad


SECRET_PATTERNS = [r"sk-[A-Za-z0-9]{20,}", r"AIza[0-9A-Za-z_\-]{30,}", r"tvly-[A-Za-z0-9]{10,}", r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----",
                   r"ghp_[A-Za-z0-9]{30,}", r"xox[baprs]-[A-Za-z0-9-]{10,}", r"AKIA[0-9A-Z]{16}"]


def test_no_secrets_or_env_files_in_the_tree():
    roots = [BACKEND] + ([BACKEND.parent / "frontend"] if (BACKEND.parent / "frontend").exists() else [])
    hits, envs = [], []
    for root in roots:
        for p in root.rglob("*"):
            if not p.is_file() or {"node_modules", "__pycache__", ".git", "dist", "uploads"} & set(p.parts):
                continue
            if p.name == ".env" or (p.name.startswith(".env.") and p.name != ".env.example"):
                envs.append(str(p))
            if p.suffix in (".py", ".ts", ".tsx", ".json", ".md", ".sql", ".yml", ".yaml", ".example", ".ini", ".txt", ".html", ".css", ".mjs") and p.name != "test_security_static.py":
                text = p.read_text(errors="ignore")
                hits += [(str(p), pat) for pat in SECRET_PATTERNS if re.search(pat, text)]
    assert not envs and not hits, (envs, hits)


def test_env_example_has_no_real_looking_secret_values():
    p = BACKEND / ".env.example"
    if not p.exists():
        pytest.skip(".env.example nahi mili")
    for line in p.read_text().splitlines():
        if re.match(r"^\s*AIW_(GEMINI|ANTHROPIC|TAVILY)\w*KEY\s*=\s*\S+", line):
            pytest.fail(f"asli jaisi key example mein: {line.split('=')[0]}")
