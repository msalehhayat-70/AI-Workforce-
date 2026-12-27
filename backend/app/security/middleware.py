"""Pure ASGI middlewares (FastAPI/Starlette ke baghair chalte hain, is liye unke asli tests yahan ho sakte hain).

Tarteeb (bahar se andar): SecurityHeaders -> RequestID/CORS -> OriginCheck -> BodyLimit -> RateLimit -> app.
CORS RateLimit se bahar rehta hai taake 429 par bhi CORS headers hon, warna browser sirf "network error" dikhata.
"""
from __future__ import annotations

import ipaddress
import json
from typing import Any, Awaitable, Callable, Iterable

from app.security.policy import Rule, normalise, rules_for
from app.security.ratelimit import RateLimiter

Scope = dict[str, Any]
Receive = Callable[[], Awaitable[dict[str, Any]]]
Send = Callable[[dict[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

BODY_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _headers(scope: Scope) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in scope.get("headers", []):
        out.setdefault(k.decode("latin-1").lower(), v.decode("latin-1"))
    return out


def client_ip(scope: Scope, trusted_proxies: int = 0) -> str:
    """Asli client ka pata. X-Forwarded-For par tab hi bharosa jab hamare apne `trusted_proxies` proxies ne usay jora ho:
    hum right-most (hamare proxy ne lagayi) entries dekhte hain, left-most (client ki likhi) nahi."""
    client = scope.get("client")
    peer = client[0] if client and client[0] else "unknown"
    if trusted_proxies > 0:
        values = [v.decode("latin-1") for k, v in scope.get("headers", []) if k.lower() == b"x-forwarded-for"]
        parts = [p.strip() for p in ",".join(values).split(",") if p.strip()]
        if len(parts) >= trusted_proxies:
            peer = parts[-trusted_proxies]
    try:
        ip = ipaddress.ip_address(peer)
    except ValueError:
        return "unknown"
    if isinstance(ip, ipaddress.IPv6Address):  # ek IPv6 user ke paas poora /64 hota hai; sab ko ek maano
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


async def _json(send: Send, status: int, code: str, message: str, request_id: str = "-", extra: list[tuple[bytes, bytes]] | None = None) -> None:
    body = json.dumps({"error": {"code": code, "message": message, "request_id": request_id}}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), *(extra or [])]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def _request_id(scope: Scope) -> str:
    st = scope.get("state")
    return str(st.get("request_id", "-")) if isinstance(st, dict) else "-"


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp, *, limiter: RateLimiter, prefix: str, trusted_proxies: int = 0,
                 enabled: bool = True, rules: Callable[[str, str], list[Rule]] = rules_for) -> None:
        self.app, self.limiter, self.prefix = app, limiter, prefix.rstrip("/")
        self.trusted, self.enabled, self.rules = trusted_proxies, enabled, rules

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled or scope["method"] == "OPTIONS":  # preflight CORS ka kaam hai
            return await self.app(scope, receive, send)
        path = scope["path"]
        if not (path == self.prefix or path.startswith(self.prefix + "/")):
            return await self.app(scope, receive, send)
        rel = normalise(path[len(self.prefix):] or "/")
        ip = client_ip(scope, self.trusted)
        for rule in self.rules(scope["method"], rel):
            d = self.limiter.hit(f"{rule.name}|{ip}", rule.limit, rule.window)
            if not d.allowed:
                return await _json(send, 429, "RATE_LIMITED", f"Too many requests. Try again in {d.retry_after} seconds.",
                                   _request_id(scope), [(b"retry-after", str(d.retry_after).encode())])
        await self.app(scope, receive, send)


def _final(state: dict[str, Any]) -> dict[str, Any]:
    state["final_sent"] = True
    return {"type": "http.request", "body": b"", "more_body": False}


class BodyLimitMiddleware:
    """Request body ki hadd: Content-Length dekh kar foran, aur chunked bheji ho to gin kar. Hadd se bara body app tak nahi pohnchta."""

    def __init__(self, app: ASGIApp, *, default_limit: int, overrides: dict[str, int] | None = None) -> None:
        self.app, self.default = app, default_limit
        self.overrides = sorted((overrides or {}).items(), key=lambda kv: -len(kv[0]))

    def _limit(self, path: str) -> int:
        for prefix, lim in self.overrides:
            if path == prefix or path.startswith(prefix + "/"):
                return lim
        return self.default

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in BODY_METHODS:
            return await self.app(scope, receive, send)
        limit = self._limit(scope["path"])
        declared = _headers(scope).get("content-length")
        if declared is not None:
            if not declared.isascii() or not declared.isdigit():
                return await _json(send, 400, "BAD_REQUEST", "Invalid Content-Length.", _request_id(scope))
            if int(declared) > limit:
                return await _json(send, 413, "PAYLOAD_TOO_LARGE", "The request is too large.", _request_id(scope))
        state: dict[str, Any] = {"seen": 0, "exceeded": False, "final_sent": False}

        async def counting_receive() -> dict[str, Any]:
            if state["exceeded"]:
                # Pehle ek khatam-body ka paigham de chuke; ab app aur parhe to "client chala gaya" (Starlette yahi samajhta hai).
                return {"type": "http.disconnect"} if state["final_sent"] else _final(state)
            msg = await receive()
            if msg["type"] == "http.request":
                state["seen"] += len(msg.get("body", b""))
                if state["seen"] > limit:
                    state["exceeded"] = True
                    return _final(state)
            return msg

        started = {"swallow": False}

        async def guarded_send(message: dict[str, Any]) -> None:
            if state["exceeded"]:
                if message["type"] == "http.response.start" and not started["swallow"]:
                    started["swallow"] = True
                    await _json(send, 413, "PAYLOAD_TOO_LARGE", "The request is too large.", _request_id(scope))
                return  # app ka apna (adhoore body par bana) jawab pheink do
            await send(message)

        await self.app(scope, counting_receive, guarded_send)


class OriginCheckMiddleware:
    """Cookie se chalne wale endpoints (refresh/logout) par: Origin bheja gaya ho to hamare frontend ka hi hona chahiye.
    Origin hai hi nahi (curl, server-to-server) to guzarne dete hain; browser cross-site POST par hamesha Origin bhejta hai."""

    def __init__(self, app: ASGIApp, *, allowed_origins: Iterable[str], protected_paths: Iterable[str]) -> None:
        self.app = app
        self.allowed = frozenset(o.rstrip("/").lower() for o in allowed_origins)
        self.protected = frozenset(protected_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in BODY_METHODS and normalise(scope["path"]) in self.protected:
            origin = _headers(scope).get("origin")
            if origin is not None and origin.rstrip("/").lower() not in self.allowed:
                return await _json(send, 403, "FORBIDDEN_ORIGIN", "This request came from an origin that is not allowed.", _request_id(scope))
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """Har jawab par safai ke headers (jo pehle se na hon). JSON API hai, is liye CSP sab kuch mana karti hai."""

    def __init__(self, app: ASGIApp, *, hsts: bool = False, csp_exempt_prefixes: Iterable[str] = ()) -> None:
        self.app, self.hsts = app, hsts
        self.exempt = tuple(csp_exempt_prefixes)

    def _extra(self, path: str) -> list[tuple[bytes, bytes]]:
        h = [
            (b"x-content-type-options", b"nosniff"),
            (b"x-frame-options", b"DENY"),
            (b"referrer-policy", b"no-referrer"),
            (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=()"),
            (b"cross-origin-opener-policy", b"same-origin"),
            (b"cross-origin-resource-policy", b"same-site"),
            (b"cache-control", b"no-store"),
        ]
        if not any(path.startswith(p) for p in self.exempt):
            h.append((b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"))
        if self.hsts:
            h.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
        return h

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]

        async def wrapped(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                present = {k.lower() for k, _ in message.get("headers", [])}
                extra = [(k, v) for k, v in self._extra(path) if k not in present]
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        await self.app(scope, receive, wrapped)
