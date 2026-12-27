import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import {
  ApiError,
  apiFetch,
  getAccessToken,
  resetClientForTests,
  setAccessToken,
  setSessionExpiredHandler,
} from "../src/api/client";

type Call = { url: string; init: RequestInit };
type Handler = (call: Call, n: number) => Response | Promise<Response>;

let calls: Call[] = [];

function mockFetch(handler: Handler): void {
  calls = [];
  globalThis.fetch = (async (url: string | URL | Request, init: RequestInit = {}) => {
    const call = { url: String(url), init };
    calls.push(call);
    return handler(call, calls.length);
  }) as typeof fetch;
}

const json = (status: number, body: unknown): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const session = (token: string) =>
  json(200, { access_token: token, token_type: "bearer", expires_in: 900, user: { id: "u1", email: "a@b.co", name: "A", role: "user", created_at: "" } });

const authHeader = (c: Call): string | null => new Headers(c.init.headers).get("Authorization");

beforeEach(() => resetClientForTests());

test("sends bearer token and includes credentials", async () => {
  setAccessToken("tok1");
  mockFetch(() => json(200, { ok: true }));
  await apiFetch("/things");
  assert.equal(authHeader(calls[0]!), "Bearer tok1");
  assert.equal(calls[0]!.init.credentials, "include");
  assert.equal(calls[0]!.url, "/api/v1/things");
});

test("parses the error envelope into ApiError", async () => {
  mockFetch(() => json(409, { error: { code: "EMAIL_TAKEN", message: "x", request_id: "req123456" } }));
  await assert.rejects(apiFetch("/auth/register", { method: "POST", body: "{}" }, { refresh: false }), (e: unknown) => {
    assert.ok(e instanceof ApiError);
    assert.equal(e.status, 409);
    assert.equal(e.code, "EMAIL_TAKEN");
    assert.equal(e.requestId, "req123456");
    return true;
  });
});

test("keeps validation details", async () => {
  mockFetch(() =>
    json(422, { error: { code: "VALIDATION_ERROR", message: "bad", details: [{ field: "body.email", message: "invalid" }] } }),
  );
  await assert.rejects(apiFetch("/x", {}, { refresh: false }), (e: unknown) => {
    assert.ok(e instanceof ApiError);
    assert.equal(e.details?.[0]?.field, "body.email");
    return true;
  });
});

test("401 triggers one refresh, then retries with the new token", async () => {
  setAccessToken("old");
  mockFetch((call) => {
    if (call.url.endsWith("/auth/refresh")) return session("new");
    return authHeader(call) === "Bearer new" ? json(200, { ok: true }) : json(401, { error: { code: "INVALID_TOKEN", message: "m" } });
  });
  const result = await apiFetch<{ ok: boolean }>("/things");
  assert.deepEqual(result, { ok: true });
  assert.equal(getAccessToken(), "new");
  assert.deepEqual(
    calls.map((c) => c.url),
    ["/api/v1/things", "/api/v1/auth/refresh", "/api/v1/things"],
  );
});

test("concurrent 401s share a single refresh request", async () => {
  setAccessToken("old");
  mockFetch(async (call) => {
    if (call.url.endsWith("/auth/refresh")) {
      await new Promise((r) => setTimeout(r, 20));
      return session("new");
    }
    return authHeader(call) === "Bearer new" ? json(200, { ok: true }) : json(401, { error: { code: "INVALID_TOKEN", message: "m" } });
  });
  await Promise.all([apiFetch("/a"), apiFetch("/b"), apiFetch("/c")]);
  assert.equal(calls.filter((c) => c.url.endsWith("/auth/refresh")).length, 1);
});

test("failed refresh clears the token, notifies, and throws 401", async () => {
  setAccessToken("old");
  let expired = 0;
  setSessionExpiredHandler(() => expired++);
  mockFetch((call) =>
    call.url.endsWith("/auth/refresh")
      ? json(401, { error: { code: "INVALID_REFRESH_TOKEN", message: "m" } })
      : json(401, { error: { code: "INVALID_TOKEN", message: "m" } }),
  );
  await assert.rejects(apiFetch("/things"), (e: unknown) => e instanceof ApiError && e.status === 401);
  assert.equal(getAccessToken(), null);
  assert.equal(expired, 1);
});

test("refresh:false never calls refresh (wrong password stays a plain 401)", async () => {
  mockFetch(() => json(401, { error: { code: "INVALID_CREDENTIALS", message: "m" } }));
  await assert.rejects(apiFetch("/auth/login", { method: "POST", body: "{}" }, { refresh: false }), (e: unknown) => {
    return e instanceof ApiError && e.code === "INVALID_CREDENTIALS";
  });
  assert.equal(calls.length, 1);
});

test("network failure becomes NETWORK_ERROR", async () => {
  mockFetch(() => {
    throw new TypeError("fetch failed");
  });
  await assert.rejects(apiFetch("/x", {}, { refresh: false }), (e: unknown) => e instanceof ApiError && e.code === "NETWORK_ERROR" && e.status === 0);
});

test("204 resolves to undefined", async () => {
  mockFetch(() => new Response(null, { status: 204 }));
  assert.equal(await apiFetch("/auth/logout", { method: "POST" }, { refresh: false }), undefined);
});

test("sets JSON content type only when a body is sent", async () => {
  mockFetch(() => json(200, {}));
  await apiFetch("/get");
  await apiFetch("/post", { method: "POST", body: "{}" });
  assert.equal(new Headers(calls[0]!.init.headers).get("Content-Type"), null);
  assert.equal(new Headers(calls[1]!.init.headers).get("Content-Type"), "application/json");
});

test("a 429 without our JSON body is still treated as rate limited", async () => {
  mockFetch(() => new Response("slow down", { status: 429 }));
  await assert.rejects(apiFetch("/x"), (e: unknown) => e instanceof ApiError && e.code === "RATE_LIMITED" && e.status === 429);
});

test("our own RATE_LIMITED body keeps its message and code", async () => {
  mockFetch(() => json(429, { error: { code: "RATE_LIMITED", message: "Too many requests. Try again in 20 seconds.", request_id: "r1" } }));
  await assert.rejects(apiFetch("/x"), (e: unknown) => e instanceof ApiError && e.code === "RATE_LIMITED" && /20 seconds/.test(e.message));
});

test("refresh being rate limited does NOT log the user out and keeps the token", async () => {
  setAccessToken("tok1");
  let expired = 0;
  setSessionExpiredHandler(() => expired++);
  mockFetch((c) => (c.url.endsWith("/auth/refresh") ? new Response("", { status: 429 }) : json(401, { error: { code: "INVALID_TOKEN", message: "x" } })));
  await assert.rejects(apiFetch("/things"), (e: unknown) => e instanceof ApiError && e.code === "RATE_LIMITED");
  assert.equal(expired, 0);
  assert.equal(getAccessToken(), "tok1");
});

test("a normal refresh failure still logs the user out", async () => {
  setAccessToken("tok1");
  let expired = 0;
  setSessionExpiredHandler(() => expired++);
  mockFetch((c) => (c.url.endsWith("/auth/refresh") ? json(401, { error: { code: "INVALID_TOKEN", message: "x" } }) : json(401, { error: { code: "INVALID_TOKEN", message: "x" } })));
  await assert.rejects(apiFetch("/things"));
  assert.equal(expired, 1);
});
