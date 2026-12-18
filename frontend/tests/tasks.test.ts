import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { resetClientForTests, setAccessToken } from "../src/api/client";
import { buildListQuery, cancelTask, createTask, getTask, listTasks } from "../src/api/tasks";

type Call = { url: string; init: RequestInit };
let calls: Call[] = [];
beforeEach(() => {
  resetClientForTests();
  setAccessToken("tok");
  calls = [];
  globalThis.fetch = (async (url: string | URL | Request, init: RequestInit = {}) => {
    calls.push({ url: String(url), init });
    return new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }), { status: 200, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
});

test("buildListQuery omits defaults and empty values", () => {
  assert.equal(buildListQuery({}), "");
  assert.equal(buildListQuery({ status: "", q: "   ", page: 1, pageSize: 20 }), "");
});

test("buildListQuery includes only what is set, and encodes the search text", () => {
  assert.equal(buildListQuery({ status: "queued", q: " 100% & more ", page: 3, pageSize: 10 }), "?status=queued&q=100%25+%26+more&page=3&page_size=10");
  assert.equal(buildListQuery({ page: 2 }), "?page=2");
});

test("buildListQuery caps the search text at 100 characters (server limit)", () => {
  assert.equal(new URLSearchParams(buildListQuery({ q: "x".repeat(150) })).get("q")?.length, 100);
});

test("listTasks sends the query and the bearer token", async () => {
  await listTasks({ status: "completed", page: 2 });
  assert.equal(calls[0]!.url, "/api/v1/tasks?status=completed&page=2");
  assert.equal(new Headers(calls[0]!.init.headers).get("Authorization"), "Bearer tok");
});

test("createTask posts request and budget", async () => {
  await createTask("Write a blog post please", 1.5);
  assert.equal(calls[0]!.init.method, "POST");
  assert.deepEqual(JSON.parse(String(calls[0]!.init.body)), { request: "Write a blog post please", budget_usd: 1.5 });
});

test("createTask sends file_id only when a file is attached", async () => {
  await createTask("Analyse my sales file please", 1, "f-1");
  assert.deepEqual(JSON.parse(String(calls[0]!.init.body)), { request: "Analyse my sales file please", budget_usd: 1, file_id: "f-1" });
});

test("getTask and cancelTask encode the id and use the right verbs", async () => {
  await getTask("a/b");
  await cancelTask("abc");
  assert.equal(calls[0]!.url, "/api/v1/tasks/a%2Fb");
  assert.equal(calls[1]!.url, "/api/v1/tasks/abc/cancel");
  assert.equal(calls[1]!.init.method, "POST");
});

import { mergeEvents, shouldPoll } from "../src/lib/polling";
import { getTaskEvents } from "../src/api/tasks";

test("getTaskEvents asks only for newer events when given a last id", async () => {
  await getTaskEvents("abc");
  await getTaskEvents("abc", 12);
  assert.equal(calls[0]!.url, "/api/v1/tasks/abc/events");
  assert.equal(calls[1]!.url, "/api/v1/tasks/abc/events?after=12");
});

test("shouldPoll is true for live statuses and false for finished ones", () => {
  for (const s of ["queued", "planning", "running", "waiting_input", "waiting_approval", "needs_review"] as const) assert.equal(shouldPoll(s), true, s);
  for (const s of ["completed", "failed", "cancelled"] as const) assert.equal(shouldPoll(s), false, s);
});

test("mergeEvents appends new events in id order without duplicates", () => {
  const old = [{ id: 1 }, { id: 2 }];
  assert.deepEqual(mergeEvents(old, [{ id: 2 }, { id: 4 }, { id: 3 }]), [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }]);
  assert.deepEqual(mergeEvents(old, []), old);
});

import { budgetUsed, formatCost } from "../src/lib/taskStatus";

test("formatCost shows tiny AI costs instead of rounding them to zero", () => {
  assert.equal(formatCost(0), "$0.00");
  assert.equal(formatCost(0.0004), "$0.0004");
  assert.equal(formatCost(0.00175), "$0.0018");
  assert.equal(formatCost(0.0123), "$0.01");
  assert.equal(formatCost(1.5), "$1.50");
});

test("budgetUsed is clamped to 0..1 and a zero budget counts as fully used", () => {
  assert.equal(budgetUsed(0.25, 0.5), 0.5);
  assert.equal(budgetUsed(2, 0.5), 1);
  assert.equal(budgetUsed(-1, 0.5), 0);
  assert.equal(budgetUsed(0, 0), 1);
});
