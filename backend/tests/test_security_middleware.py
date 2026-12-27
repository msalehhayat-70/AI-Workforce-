import pytest

from app.security.middleware import BodyLimitMiddleware, OriginCheckMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware, client_ip
from app.security.policy import rules_for
from app.security.ratelimit import RateLimiter
from tests.asgi_harness import Probe, call

P = "/api/v1"


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def rl_app(probe=None, trusted=0, enabled=True, clock=None):
    probe = probe or Probe()
    return RateLimitMiddleware(probe, limiter=RateLimiter(clock or Clock()), prefix=P, trusted_proxies=trusted, enabled=enabled), probe


# ---------------- policy ----------------
def names(method, path):
    return {r.name for r in rules_for(method, path)}


def test_policy_matches_sensitive_routes():
    assert {"login-minute", "login-hour", "global"} <= names("POST", "/auth/login")
    assert "register" in names("POST", "/auth/register") and "task-create" in names("POST", "/tasks")
    assert "report" in names("GET", "/tasks/abc/report") and "upload" in names("POST", "/files")
    assert "approval-act" in names("POST", "/approvals/x/approve") and "memory-delete" in names("DELETE", "/memories/x")
    assert "task-act" in names("POST", "/tasks/x/retry") and "stream" in names("GET", "/tasks/x/stream")


def test_policy_ignores_trailing_slash_and_has_no_global_for_health():
    assert names("POST", "/auth/login/") == names("POST", "/auth/login")
    assert names("GET", "/health") == {"health"} and names("GET", "/health/db") == {"health"}
    assert names("GET", "/tasks") == {"global"} and "task-create" not in names("GET", "/tasks")


# ---------------- rate limit middleware ----------------
def test_login_blocked_after_ten_per_minute_with_standard_429():
    app, probe = rl_app()
    codes = [call(app, "POST", f"{P}/auth/login")["status"] for _ in range(12)]
    assert codes == [200] * 10 + [429, 429] and probe.calls == 10
    r = call(app, "POST", f"{P}/auth/login")
    assert r["json"]["error"]["code"] == "RATE_LIMITED" and int(r["h"]["retry-after"]) >= 1 and "seconds" in r["json"]["error"]["message"]
    assert r["h"]["content-type"] == "application/json"


def test_other_ips_are_not_affected():
    app, _ = rl_app()
    for _ in range(11): call(app, "POST", f"{P}/auth/login", client=("9.9.9.9", 1))
    assert call(app, "POST", f"{P}/auth/login", client=("8.8.8.8", 1))["status"] == 200


def test_trailing_slash_and_query_do_not_bypass():
    app, _ = rl_app()
    for p in [f"{P}/auth/login", f"{P}/auth/login/", f"{P}/auth/login/", f"{P}/auth/login"] * 3:
        call(app, "POST", p)
    assert call(app, "POST", f"{P}/auth/login/")["status"] == 429


def test_options_preflight_and_non_api_paths_are_never_limited():
    app, probe = rl_app()
    for _ in range(50): assert call(app, "OPTIONS", f"{P}/auth/login")["status"] == 200
    for _ in range(50): assert call(app, "GET", "/docs")["status"] == 200


def test_health_is_limited_separately_and_does_not_eat_global_budget():
    app, _ = rl_app()
    for _ in range(120): assert call(app, "GET", f"{P}/health")["status"] == 200
    assert call(app, "GET", f"{P}/health")["status"] == 429
    assert call(app, "GET", f"{P}/tasks")["status"] == 200


def test_global_limit_applies_to_everything_else():
    app, _ = rl_app()
    codes = [call(app, "GET", f"{P}/usage/summary")["status"] for _ in range(602)]
    assert codes[:600] == [200] * 600 and codes[600:] == [429, 429]


def test_limit_lifts_after_the_window():
    c = Clock(); app, _ = rl_app(clock=c)
    for _ in range(12): call(app, "POST", f"{P}/auth/login")
    c.t += 130
    assert call(app, "POST", f"{P}/auth/login")["status"] == 200


def test_x_forwarded_for_is_ignored_unless_proxies_are_trusted():
    app, _ = rl_app(trusted=0)
    for i in range(11): call(app, "POST", f"{P}/auth/login", headers={"X-Forwarded-For": f"10.0.0.{i}"})
    assert call(app, "POST", f"{P}/auth/login", headers={"X-Forwarded-For": "10.9.9.9"})["status"] == 429  # header badalne se bach nahi sakta


def test_trusted_proxy_uses_the_address_our_proxy_appended_not_the_client_written_one():
    app, _ = rl_app(trusted=1)
    for i in range(11):  # hamlawar left mein jo marzi likhe; sach wahi hai jo proxy ne aakhir mein lagaya
        call(app, "POST", f"{P}/auth/login", headers={"X-Forwarded-For": f"{i}.{i}.{i}.{i}, 203.0.113.7"}, client=("10.0.0.1", 1))
    assert call(app, "POST", f"{P}/auth/login", headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.7"}, client=("10.0.0.1", 1))["status"] == 429
    assert call(app, "POST", f"{P}/auth/login", headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.8"}, client=("10.0.0.1", 1))["status"] == 200


def test_disabled_limiter_passes_everything():
    app, probe = rl_app(enabled=False)
    for _ in range(40): assert call(app, "POST", f"{P}/auth/login")["status"] == 200


def test_client_ip_rules():
    mk = lambda xff=None, client=("1.2.3.4", 1): {"headers": [(b"x-forwarded-for", xff.encode())] if xff else [], "client": client}
    assert client_ip(mk()) == "1.2.3.4" and client_ip(mk("9.9.9.9")) == "1.2.3.4"
    assert client_ip(mk("9.9.9.9, 5.6.7.8"), 1) == "5.6.7.8" and client_ip(mk("9.9.9.9, 5.6.7.8"), 2) == "9.9.9.9"
    assert client_ip(mk("5.6.7.8"), 3) == "1.2.3.4"  # chain chhoti hai: peer par wapas
    assert client_ip(mk("not-an-ip"), 1) == "unknown" and client_ip({"headers": [], "client": None}) == "unknown"
    assert client_ip(mk(client=("2001:db8::1", 1))) == client_ip(mk(client=("2001:db8::ffff", 1))) == "2001:db8::/64"
    assert client_ip(mk(client=("2001:db8:0:1::1", 1))) != "2001:db8::/64"


# ---------------- body limit ----------------
def bl(limit=100, overrides=None, probe=None):
    probe = probe or Probe()
    return BodyLimitMiddleware(probe, default_limit=limit, overrides=overrides), probe


def test_declared_oversize_is_rejected_without_running_the_app():
    app, probe = bl()
    r = call(app, "POST", f"{P}/memories", chunks=(b"x" * 101,), content_length=101)
    assert r["status"] == 413 and r["json"]["error"]["code"] == "PAYLOAD_TOO_LARGE" and probe.calls == 0


def test_exact_limit_passes():
    app, probe = bl()
    assert call(app, "POST", f"{P}/memories", chunks=(b"x" * 100,), content_length=100)["status"] == 200 and probe.read == 100


def test_chunked_body_without_content_length_is_cut_off_and_answered_413():
    app, probe = bl(limit=100)
    r = call(app, "POST", f"{P}/memories", chunks=tuple(b"x" * 40 for _ in range(50)))
    assert r["status"] == 413 and r["json"]["error"]["code"] == "PAYLOAD_TOO_LARGE" and probe.read <= 140  # 2000 bytes mein se sirf thoda parha


def test_a_lying_content_length_cannot_sneak_a_big_body():
    app, probe = bl(limit=100)
    r = call(app, "POST", f"{P}/memories", chunks=(b"x" * 500,), content_length=10)
    assert r["status"] == 413 and probe.read <= 500


def test_overrides_use_the_longest_matching_prefix_and_do_not_leak():
    app, probe = bl(100, {f"{P}/files": 1000})
    assert call(app, "POST", f"{P}/files", chunks=(b"x" * 900,), content_length=900)["status"] == 200
    assert call(app, "POST", f"{P}/filesystem", chunks=(b"x" * 900,), content_length=900)["status"] == 413  # "/filesystem" files nahi hai
    assert call(app, "POST", f"{P}/memories", chunks=(b"x" * 900,), content_length=900)["status"] == 413


def test_get_requests_are_not_body_checked():
    app, probe = bl()
    assert call(app, "GET", f"{P}/tasks", content_length=10_000)["status"] == 200


@pytest.mark.parametrize("bad", ["abc", "-5", "1e3", "١٢٣", " 5", "5 5", ""])
def test_malformed_content_length_is_a_400(bad):
    app, probe = bl()
    r = call(app, "POST", f"{P}/memories", headers={"Content-Length": bad})
    assert r["status"] == 400 and probe.calls == 0


# ---------------- origin check ----------------
def oc():
    probe = Probe()
    return OriginCheckMiddleware(probe, allowed_origins=["http://localhost:5173/"], protected_paths=[f"{P}/auth/refresh", f"{P}/auth/logout"]), probe


def test_foreign_origin_cannot_use_the_cookie_endpoints():
    app, probe = oc()
    for origin in ["https://evil.example", "null", "http://localhost:5174", "http://localhost:5173.evil.example", "http://LOCALHOST:5173@evil.example"]:
        r = call(app, "POST", f"{P}/auth/refresh", headers={"Origin": origin})
        assert r["status"] == 403 and r["json"]["error"]["code"] == "FORBIDDEN_ORIGIN", origin
    assert probe.calls == 0


def test_our_own_origin_and_missing_origin_are_allowed():
    app, probe = oc()
    assert call(app, "POST", f"{P}/auth/refresh", headers={"Origin": "http://localhost:5173"})["status"] == 200
    assert call(app, "POST", f"{P}/auth/logout", headers={"Origin": "HTTP://LOCALHOST:5173/"})["status"] == 200
    assert call(app, "POST", f"{P}/auth/refresh")["status"] == 200  # curl / server-to-server


def test_trailing_slash_variant_is_still_protected_and_other_paths_are_not_checked():
    app, _ = oc()
    assert call(app, "POST", f"{P}/auth/refresh/", headers={"Origin": "https://evil.example"})["status"] == 403
    assert call(app, "POST", f"{P}/tasks", headers={"Origin": "https://evil.example"})["status"] == 200  # Bearer token se chalta hai, cookie se nahi
    assert call(app, "GET", f"{P}/auth/refresh", headers={"Origin": "https://evil.example"})["status"] == 200


# ---------------- security headers ----------------
def sh(probe=None, **kw):
    return SecurityHeadersMiddleware(probe or Probe(), csp_exempt_prefixes=("/docs", "/openapi.json"), **kw)


def test_all_headers_present_on_success_and_on_errors():
    for status in (200, 404, 500):
        h = call(sh(Probe(status=status)), "GET", f"{P}/tasks")["h"]
        assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY" and h["referrer-policy"] == "no-referrer"
        assert "frame-ancestors 'none'" in h["content-security-policy"] and "default-src 'none'" in h["content-security-policy"]
        assert h["cache-control"] == "no-store" and "camera=()" in h["permissions-policy"] and h["cross-origin-opener-policy"] == "same-origin"
        assert "strict-transport-security" not in h


def test_hsts_only_when_enabled_and_never_duplicated():
    r = call(sh(hsts=True), "GET", f"{P}/tasks")
    assert r["h"]["strict-transport-security"].startswith("max-age=31536000")
    assert sum(1 for k, _ in r["headers"] if k == b"strict-transport-security") == 1


def test_app_headers_win_over_defaults():
    r = call(sh(Probe(headers=[(b"cache-control", b"private, max-age=5"), (b"x-frame-options", b"SAMEORIGIN")])), "GET", f"{P}/tasks")
    assert r["h"]["cache-control"] == "private, max-age=5" and r["h"]["x-frame-options"] == "SAMEORIGIN"
    assert sum(1 for k, _ in r["headers"] if k == b"cache-control") == 1


def test_docs_are_exempt_from_the_strict_csp_but_keep_the_other_headers():
    h = call(sh(), "GET", "/docs")["h"]
    assert "content-security-policy" not in h and h["x-content-type-options"] == "nosniff"


def test_429_from_rate_limiter_also_gets_security_headers():
    inner, _ = rl_app()
    app = sh(inner)
    for _ in range(11): call(app, "POST", f"{P}/auth/login")
    r = call(app, "POST", f"{P}/auth/login")
    assert r["status"] == 429 and r["h"]["x-content-type-options"] == "nosniff" and "retry-after" in r["h"]


def test_a_greedy_app_cannot_pull_more_than_the_limit_through_the_body_limiter():
    probe = Probe(read_body="greedy")
    app = BodyLimitMiddleware(probe, default_limit=100)
    r = call(app, "POST", f"{P}/memories", chunks=tuple(b"x" * 40 for _ in range(50)))
    assert r["status"] == 413 and probe.read <= 120
