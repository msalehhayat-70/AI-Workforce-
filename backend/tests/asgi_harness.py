"""Chhota ASGI test harness: asli middleware ko bina FastAPI ke chalata hai."""
import asyncio
import json


class Probe:
    """Andar wali 'app': kitni baar chali, body kitna parha, aur kya jawab diya."""
    def __init__(self, status=200, headers=None, read_body=True, body=b'{"ok":true}'):
        self.calls, self.read, self.status, self.extra, self.read_body, self.body = 0, 0, status, headers or [], read_body, body

    async def __call__(self, scope, receive, send):
        self.calls += 1
        if self.read_body == "greedy":  # app jo more_body=False ke baad bhi parhti rahe
            while True:
                m = await receive()
                if m["type"] == "http.disconnect":
                    break
                self.read += len(m.get("body", b""))
        elif self.read_body:
            while True:
                m = await receive()
                self.read += len(m.get("body", b""))
                if not m.get("more_body", False):
                    break
        await send({"type": "http.response.start", "status": self.status, "headers": [(b"content-type", b"application/json"), *self.extra]})
        await send({"type": "http.response.body", "body": self.body})


def call(app, method="GET", path="/api/v1/tasks", headers=None, chunks=(b"",), client=("1.2.3.4", 5000), content_length=None):
    hs = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    if content_length is not None:
        hs.append((b"content-length", str(content_length).encode()))
    scope = {"type": "http", "method": method, "path": path, "headers": hs, "client": client, "state": {}}
    out = {"status": None, "headers": [], "body": b""}
    queue = list(chunks)

    async def receive():
        if queue:
            c = queue.pop(0)
            return {"type": "http.request", "body": c, "more_body": bool(queue)}
        return {"type": "http.disconnect"}

    async def send(m):
        if m["type"] == "http.response.start":
            out["status"], out["headers"] = m["status"], m["headers"]
        elif m["type"] == "http.response.body":
            out["body"] += m.get("body", b"")

    asyncio.run(app(scope, receive, send))
    out["h"] = {k.decode(): v.decode() for k, v in out["headers"]}
    out["json"] = json.loads(out["body"]) if out["body"][:1] == b"{" else None
    return out
