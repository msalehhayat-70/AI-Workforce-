"""Release files ki static jaanch: Docker, compose, nginx, CI, demo script.

Docker yahan (aur kai CI machines par) nahi chalta, is liye ye tests files ko padhte hain aur wo ghaltiyan pakadte hain
jo image banne ya start hone se pehle hi dikh jati hain. Ye image ko build NAHI karte: `docker compose build` CI ke
`docker` job mein hota hai.
"""
import ast
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]  # repo root: backend/, frontend/, docker-compose.yml, .github/
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def read(p: Path) -> str:
    assert p.exists(), f"{p} maujood nahi"
    return p.read_text(encoding="utf-8")


def yaml_load(p: Path):
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load(read(p))


# ---------- docker-compose.yml ----------

def compose():
    return yaml_load(ROOT / "docker-compose.yml")


def test_compose_has_the_expected_services_and_profiles():
    c = compose()["services"]
    assert set(c) == {"db", "migrate", "api", "worker", "web"}
    # db profile ke baghair: `docker compose up -d db` (development) bina .env ke chalta rahe.
    assert "profiles" not in c["db"]
    for name in ("migrate", "api", "worker", "web"):
        assert c[name]["profiles"] == ["app"], name


def test_database_and_api_are_not_exposed_to_the_network():
    c = compose()["services"]
    ports = c["db"]["ports"]
    assert ports and all(str(p).startswith("127.0.0.1:") for p in ports), "db sirf localhost par"
    assert "ports" not in c["api"], "api sirf nginx ko dikhni chahiye"
    assert "ports" not in c["worker"] and "ports" not in c["migrate"]
    assert c["web"]["ports"], "web hi bahar ka darwaza hai"


def test_startup_order_migrate_then_api_and_worker():
    c = compose()["services"]
    assert c["migrate"]["command"] == ["alembic", "upgrade", "head"]
    assert c["migrate"].get("restart") == "no"
    for name in ("api", "worker"):
        assert c[name]["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    assert c["migrate"]["depends_on"]["db"]["condition"] == "service_healthy"
    assert c["web"]["depends_on"]["api"]["condition"] == "service_healthy"
    assert c["worker"]["command"] == ["python", "-m", "app.worker"]
    assert "healthcheck" in c["api"] and "healthcheck" in c["db"]


def test_api_and_worker_share_the_same_uploads_folder():
    c = compose()["services"]
    assert c["api"]["volumes"] == c["worker"]["volumes"], "dono ko ek hi uploads volume dikhna chahiye"
    mount = c["api"]["volumes"][0].split(":")[1]
    for name in ("api", "worker"):
        assert c[name]["environment"]["AIW_UPLOAD_DIR"] == mount
    assert mount in (BACKEND / "Dockerfile").read_text()


def test_nginx_is_the_one_trusted_proxy():
    env = compose()["services"]["api"]["environment"]
    assert str(env["AIW_TRUSTED_PROXY_COUNT"]) == "1"


def test_backend_services_use_one_image_and_pinned_tags():
    c = compose()["services"]
    assert len({c[n]["image"] for n in ("migrate", "api", "worker")}) == 1
    for name, svc in c.items():
        tag = svc["image"].rsplit(":", 1)
        assert len(tag) == 2 and tag[1] != "latest", f"{name}: image ka tag pinned hona chahiye"


def test_compose_holds_no_secrets():
    text = "\n".join(l for l in read(ROOT / "docker-compose.yml").splitlines() if not l.strip().startswith("#"))
    assert "AIW_JWT_SECRET" not in text, "JWT secret .env se aata hai, compose mein nahi"
    for key in re.findall(r"^\s*(AIW_[A-Z_]*(?:KEY|SECRET|PASSWORD)[A-Z_]*)\s*:", text, re.M):
        raise AssertionError(f"{key}: secret compose mein likha nahi jana chahiye")
    assert "sk-" not in text and "AKIA" not in text
    for svc in compose()["services"].values():
        if svc["image"].startswith("aiw-backend"):
            assert svc["env_file"] in (".env", [".env"])


# ---------- backend image ----------

def test_backend_dockerfile_runs_as_a_non_root_user():
    lines = [l.strip() for l in read(BACKEND / "Dockerfile").splitlines() if l.strip() and not l.startswith("#")]
    users = [i for i, l in enumerate(lines) if l.startswith("USER ")]
    assert users, "USER nahi: container root se chalega"
    assert lines[users[-1]] not in ("USER root", "USER 0")
    copy_app = max(i for i, l in enumerate(lines) if l.startswith("COPY "))
    assert users[-1] > copy_app, "USER aakhir mein, taa-ke baqi steps ke liye root rahe"
    assert any("useradd" in l for l in lines)
    assert any(l.startswith("CMD ") and "--no-server-header" in l and '"0.0.0.0"' in l for l in lines)


def test_backend_image_has_pdf_fonts_and_no_test_packages():
    d = read(BACKEND / "Dockerfile")
    assert "fonts-dejavu-core" in d
    assert "--no-install-recommends" in d and "rm -rf /var/lib/apt/lists" in d
    assert "/^# testing/,$d" in d, "testing packages image mein nahi jane chahiye"
    assert "COPY .env" not in d


def test_httpx_is_a_runtime_dependency():
    # httpx asli LLM/search/webhook calls ke liye chahiye; pehle sirf "# testing" ke neeche tha aur image mein nahi jata.
    req = read(BACKEND / "requirements.txt")
    runtime, testing = req.split("# testing")
    assert "httpx" in runtime and "httpx" not in testing
    assert "pytest" in testing and "pytest" not in runtime
    for pkg in ("reportlab", "python-docx", "psycopg", "alembic", "argon2-cffi", "pyjwt", "uvicorn"):
        assert pkg in runtime


def test_dockerignore_keeps_secrets_and_tests_out_of_the_image():
    di = read(BACKEND / ".dockerignore").splitlines()
    assert ".env" in di and ".env.*" in di and "tests/" in di
    assert "!.env.example" in di
    assert ".env" in read(FRONTEND / ".dockerignore").splitlines()


# ---------- frontend image and nginx ----------

def test_frontend_image_is_nginx_without_node():
    d = read(FRONTEND / "Dockerfile")
    stages = re.findall(r"^FROM\s+(\S+)", d, re.M)
    assert stages[0].startswith("node:") and stages[-1].startswith("nginxinc/nginx-unprivileged:")
    assert "latest" not in " ".join(stages)
    assert "EXPOSE 8080" in d
    assert "COPY --from=build /app/dist" in d


def nginx() -> str:
    return read(FRONTEND / "nginx.conf")


def test_nginx_streams_events_without_buffering():
    api = nginx().split("location /api/")[1].split("location ")[0]
    assert "proxy_buffering off" in api, "SSE live stream ke liye zaroori"
    assert "proxy_read_timeout" in api
    assert "proxy_http_version 1.1" in api


def test_nginx_overwrites_the_client_ip_instead_of_appending():
    api = nginx().split("location /api/")[1].split("location ")[0]
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in api
    assert "$proxy_add_x_forwarded_for" not in nginx(), "client ka bheja hua header aage nahi jana chahiye"


def test_nginx_limits_the_body_and_hides_its_version():
    n = nginx()
    assert re.search(r"client_max_body_size\s+4m;", n)
    assert "server_tokens off;" in n


def test_frontend_csp_blocks_inline_script_and_framing():
    n = nginx()
    csps = re.findall(r'Content-Security-Policy "([^"]+)"', n)
    assert csps, "frontend par CSP nahi"
    for csp in csps:
        script = re.search(r"script-src ([^;]+)", csp).group(1)
        assert script.strip() == "'self'", "script-src mein 'unsafe-inline' ya 'unsafe-eval' nahi"
        assert "frame-ancestors 'none'" in csp and "default-src 'self'" in csp and "connect-src 'self'" in csp


def test_every_non_api_location_repeats_the_security_headers():
    # nginx mein add_header andar wale block mein upar wale ko bhula deta hai.
    n = nginx()
    for loc in ("location /assets/", "location / {"):
        block = n.split(loc)[1].split("location ")[0] if loc != "location / {" else n.split(loc)[1]
        assert "X-Content-Type-Options" in block, loc
    root = n.split("location / {")[1]
    for h in ("X-Frame-Options", "Referrer-Policy", "Content-Security-Policy", "Permissions-Policy"):
        assert h in root, h
    assert "no-cache" in root, "index.html cache nahi honi chahiye"


def test_index_html_has_no_inline_script_so_the_csp_works():
    html = read(FRONTEND / "index.html")
    tags = re.findall(r"<script\b([^>]*)>", html)
    assert tags
    for attrs in tags:
        assert "src=" in attrs, "inline <script> CSP se block ho jayega"
    assert (FRONTEND / "public" / "theme-init.js").exists()
    assert 'src="/theme-init.js"' in html


# ---------- CI ----------

def test_ci_workflow_is_minimal_and_safe():
    wf = yaml_load(ROOT / ".github" / "workflows" / "ci.yml")
    assert wf["permissions"] == {"contents": "read"}
    text = read(ROOT / ".github" / "workflows" / "ci.yml")
    assert "pull_request_target" not in text, "fork ke code ko secrets nahi milne chahiye"
    assert "secrets." not in text
    jobs = wf["jobs"]
    assert {"backend", "frontend", "docker", "audit"} <= set(jobs)
    assert jobs["audit"].get("continue-on-error") is True and "continue-on-error" not in jobs["backend"]
    assert set(jobs["docker"]["needs"]) == {"backend", "frontend"}
    for uses in re.findall(r"uses:\s*(\S+)", text):
        assert re.search(r"@v\d+$", uses), f"{uses}: version pinned nahi"
    assert "services" in jobs["backend"] and "postgres:16" in jobs["backend"]["services"]["postgres"]["image"]


def test_ci_checks_migrations_both_ways_and_runs_the_suites():
    text = read(ROOT / ".github" / "workflows" / "ci.yml")
    up, down = text.index("alembic upgrade head"), text.index("alembic downgrade base")
    assert up < down < text.rindex("alembic upgrade head")
    assert "pytest" in text and "npm test" in text and "npm run build" in text
    assert "docker compose --profile app build" in text


# ---------- demo script and version ----------

def test_demo_script_uses_only_the_standard_library_and_no_fixed_password():
    src = read(ROOT / "scripts" / "demo.py")
    mods = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module.split(".")[0])
    assert mods <= set(sys.stdlib_module_names) | {"__future__"}, mods - set(sys.stdlib_module_names)
    assert "secrets.token_urlsafe" in src, "password random hona chahiye"
    assert not re.search(r"password\s*=\s*[\"']", src)


def test_versions_agree_across_backend_frontend_and_docs():
    cfg = re.search(r'version: str = "([^"]+)"', read(BACKEND / "app" / "core" / "config.py")).group(1)
    pkg = json.loads(read(FRONTEND / "package.json"))["version"]
    assert cfg == pkg
    compose_tags = {s["image"].split(":")[1] for s in compose()["services"].values() if s["image"].startswith("aiw-")} if pytest.importorskip("yaml") else set()
    assert compose_tags == {cfg}, "compose ke image tags version se mel khane chahiye"
    assert f"v{cfg}" in read(ROOT / "README.md")


def test_env_example_has_no_filled_secret():
    ex = read(ROOT / ".env.example")
    assert re.search(r"^AIW_JWT_SECRET=\s*$", ex, re.M), "misal mein secret khaali hona chahiye"
    for line in ex.splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        assert not (k.endswith(("KEY", "SECRET", "PASSWORD")) and v.strip()), k
