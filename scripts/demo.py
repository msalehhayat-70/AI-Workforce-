#!/usr/bin/env python3
"""Demo / smoke script: chalti hui API par poora safar chalata hai.

    python scripts/demo.py                       # http://localhost:8080 (docker compose stack)
    python scripts/demo.py --base http://localhost:8000

Register -> login -> task banao -> khatam hone ka intezar -> result, events aur PDF/Word report -> approvals ->
usage -> logout. Sirf standard library; koi package install nahi. Har step ka natija OK/FAIL, aakhir mein
exit code 0 (sab theek) ya 1. Worker chalta hona chahiye (docker compose mein hai).
Har run apna alag demo account banata hai (email mein random hissa), password sirf is process ki memory mein rehta hai.
"""
from __future__ import annotations

import argparse
import json
import secrets
import sys
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar


# Task ke status (database ke CHECK ke mutabiq). READY = report ban sakti hai.
READY = ("completed", "needs_review", "waiting_approval")
FINISHED = READY + ("failed", "cancelled", "waiting_input")


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/") + "/api/v1"
        self.token: str | None = None
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method: str, path: str, body: dict | None = None, raw: bool = False):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=30) as r:
                payload = r.read()
                if raw:
                    return r.status, payload, dict(r.headers)
                return r.status, (json.loads(payload) if payload else None), dict(r.headers)
        except urllib.error.HTTPError as e:
            payload = e.read()
            try:
                return e.code, json.loads(payload), dict(e.headers)
            except ValueError:
                return e.code, {"raw": payload[:200].decode("utf-8", "replace")}, dict(e.headers)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://localhost:8080", help="API ka address (default: docker compose stack)")
    ap.add_argument("--timeout", type=int, default=120, help="task ke liye intezar (seconds)")
    args = ap.parse_args()

    results: list[tuple[str, bool, str]] = []

    def step(name: str, ok: bool, note: str = "") -> bool:
        results.append((name, ok, note))
        print(f"  {'OK  ' if ok else 'FAIL'} {name}" + (f"  ({note})" if note else ""))
        return ok

    c = Client(args.base)
    email = f"demo-{secrets.token_hex(4)}@example.com"
    password = secrets.token_urlsafe(18)
    print(f"Demo: {c.base}  account: {email}")

    try:
        st, body, _ = c.call("GET", "/health")
        if not step("API chal rahi hai", st == 200 and body.get("status") == "ok", f"version {body.get('version')}"):
            return finish(results)
        st, body, _ = c.call("GET", "/health/db")
        step("Database jawab deta hai", st == 200)

        st, body, _ = c.call("POST", "/auth/register", {"email": email, "password": password, "name": "Demo User"})
        if not step("Register", st == 201, f"HTTP {st}"):
            return finish(results)
        st, body, _ = c.call("POST", "/auth/login", {"email": email, "password": password})
        if not step("Login", st == 200 and "access_token" in (body or {}), f"HTTP {st}"):
            return finish(results)
        c.token = body["access_token"]

        st, body, _ = c.call("POST", "/tasks", {"title": "Demo: solar panel market summary",
                                                 "request": "Research the home solar panel market and write a short report."})
        if not step("Task banaya (queue mein)", st == 202, f"HTTP {st}"):
            return finish(results)
        tid = body["id"]

        status = "?"
        deadline = time.time() + args.timeout
        while time.time() < deadline:
            st, body, _ = c.call("GET", f"/tasks/{tid}")
            status = body.get("status", "?") if st == 200 else f"HTTP {st}"
            if status in FINISHED:
                break
            time.sleep(2)
        if not step("Task khatam hua", status in READY, f"status: {status}"):
            return finish(results)

        st, body, _ = c.call("GET", f"/tasks/{tid}/events")
        n = len((body or {}).get("items", [])) if st == 200 else 0
        step("Activity log hai", st == 200 and n > 0, f"{n} events")

        for fmt, magic in (("pdf", b"%PDF"), ("docx", b"PK")):
            st, payload, hdrs = c.call("GET", f"/tasks/{tid}/report?format={fmt}", raw=True)
            step(f"{fmt.upper()} report", st == 200 and payload[:len(magic)] == magic, f"{len(payload) if st == 200 else 0} bytes")

        st, body, _ = c.call("GET", "/usage/summary?days=30")
        step("Usage summary", st == 200)
        st, body, _ = c.call("GET", "/approvals")
        step("Approvals list", st == 200)

        st, _, _ = c.call("POST", "/auth/logout")
        step("Logout", st in (200, 204), f"HTTP {st}")
    except (urllib.error.URLError, OSError) as e:
        step("API tak pahunch", False, str(e))
    return finish(results)


def finish(results: list[tuple[str, bool, str]]) -> int:
    bad = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(bad)}/{len(results)} steps theek" + ("" if not bad else f"; fail: {', '.join(r[0] for r in bad)}"))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
