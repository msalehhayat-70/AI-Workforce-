import assert from "node:assert/strict";
import { test } from "node:test";

import { backoffDelay, parseTaskEvent, startLive, type LiveState, type OpenStream } from "../src/lib/live";
import type { TaskEvent } from "../src/api/tasks";

const enc = new TextEncoder();
const stream = (chunks: string[], hang = false): ReadableStream<Uint8Array> =>
  new ReadableStream({
    start(c) {
      chunks.forEach((x) => c.enqueue(enc.encode(x)));
      if (!hang) c.close();
    },
  });
const ev = (id: number, type = "step_started", step_id: string | null = null) =>
  `id: ${id}\nevent: task_event\ndata: ${JSON.stringify({ id, type, message: "m" + id, created_at: "2026-12-11T10:00:00Z", step_id })}\n\n`;
const progress = `event: progress\ndata: {"status":"running","steps":[]}\n\n`;
const end = (s = "completed") => `event: end\ndata: {"status":"${s}"}\n\n`;

const tick = () => new Promise((r) => setTimeout(r, 5));
async function until(cond: () => boolean, ms = 1000) {
  const t0 = Date.now();
  while (!cond()) {
    if (Date.now() - t0 > ms) throw new Error("timeout waiting for condition");
    await tick();
  }
}

function harness(open: OpenStream, maxFailures?: number) {
  const events: TaskEvent[] = [];
  const states: LiveState[] = [];
  const ends: string[] = [];
  let progressed = 0;
  const sleeps: number[] = [];
  const live = startLive(
    { onEvent: (e) => events.push(e), onProgress: () => progressed++, onEnd: (s) => ends.push(s), onState: (s) => states.push(s) },
    { open, maxFailures, sleep: async (ms) => { sleeps.push(ms); await new Promise((r) => setTimeout(r, 0)); } }  // event loop ko saans: bug ho to hang nahi, timeout se fail,
  );
  return { live, events, states, ends, sleeps, progressed: () => progressed };
}

test("delivers events, progress and end; state goes connecting -> live", async () => {
  const h = harness(async () => stream([progress, ev(1), ev(2), end()]));
  await until(() => h.ends.length === 1);
  assert.deepEqual(h.events.map((e) => e.id), [1, 2]);
  assert.equal(h.progressed(), 1);
  assert.deepEqual(h.ends, ["completed"]);
  assert.deepEqual(h.states, ["connecting", "live"]);
});

test("reconnects with Last-Event-ID = highest id seen, after the stream drops", async () => {
  const seen: number[] = [];
  let n = 0;
  const h = harness(async (last) => {
    seen.push(last);
    n++;
    return n === 1 ? stream([ev(1), ev(5)]) : stream([ev(6), end()]);
  });
  await until(() => h.ends.length === 1);
  assert.deepEqual(seen, [0, 5]);
  assert.deepEqual(h.events.map((e) => e.id), [1, 5, 6]);
  assert.ok(h.states.includes("reconnecting"));
});

test("an event split across network chunks still arrives once", async () => {
  const full = ev(3);
  const h = harness(async () => stream([full.slice(0, 10), full.slice(10, 40), full.slice(40), end()]));
  await until(() => h.ends.length === 1);
  assert.deepEqual(h.events.map((e) => e.id), [3]);
});

test("open() failures back off, then fall back to polling after maxFailures", async () => {
  const h = harness(async () => { throw new Error("down"); }, 3);
  await until(() => h.states.includes("polling"));
  assert.deepEqual(h.sleeps, [1000, 2000]); // 3. nakami par sleep nahi, seedha polling
  assert.equal(h.states.at(-1), "polling");
});

test("a stream that closes without sending anything counts as a failure", async () => {
  const h = harness(async () => stream([]), 3);
  await until(() => h.states.includes("polling"));
  assert.equal(h.ends.length, 0);
});

test("success resets the failure count", async () => {
  let n = 0;
  const h = harness(async () => {
    n++;
    if (n % 2 === 1) throw new Error("flaky");
    return n < 8 ? stream([progress]) : stream([end()]);
  }, 2);
  await until(() => h.ends.length === 1);
  assert.ok(!h.states.includes("polling"), "flaky but recovering connection must not give up");
});

test("server error events count as failures (no endless hammering)", async () => {
  const err = `event: error\ndata: {"code":"STREAM_ERROR"}\n\n`;
  const h = harness(async () => stream(["retry: 3000\n\n", err]), 3);
  await until(() => h.states.includes("polling"));
  assert.equal(h.ends.length, 0);
});

test("a server 'reconnect' (max duration) is not a failure and reconnects quickly", async () => {
  let n = 0;
  const h = harness(async () => (++n === 1 ? stream([progress, `event: reconnect\ndata: {}\n\n`]) : stream([end()])), 1);
  await until(() => h.ends.length === 1);
  assert.ok(!h.states.includes("polling"));
  assert.deepEqual(h.sleeps, [500]);
});

test("stop() prevents any further handler calls", async () => {
  const h = harness(async () => stream([ev(1)], true));
  await until(() => h.events.length === 1);
  h.live.stop();
  const before = [h.events.length, h.states.length];
  await tick(); await tick();
  assert.deepEqual([h.events.length, h.states.length], before);
});

test("malformed task_event JSON is ignored, valid ones still delivered", async () => {
  const bad = `id: 1\nevent: task_event\ndata: {not json\n\n`;
  const wrong = `id: 2\nevent: task_event\ndata: {"id":"x","type":1}\n\n`;
  const h = harness(async () => stream([bad, wrong, ev(3), end()]));
  await until(() => h.ends.length === 1);
  assert.deepEqual(h.events.map((e) => e.id), [3]);
});

test("backoffDelay grows then caps", () => {
  assert.deepEqual([1, 2, 3, 4, 5, 6, 50].map(backoffDelay), [1000, 2000, 4000, 8000, 15000, 15000, 15000]);
  assert.equal(backoffDelay(0), 1000);
});

test("parseTaskEvent validates shape and step_id", () => {
  assert.equal(parseTaskEvent("nope"), null);
  assert.equal(parseTaskEvent("[]"), null);
  assert.equal(parseTaskEvent('{"id":1.5,"type":"a","message":"m","created_at":"t"}'), null);
  assert.equal(parseTaskEvent('{"id":1,"type":"a","message":"m","created_at":"t","step_id":5}')?.step_id, null);
  assert.equal(parseTaskEvent('{"id":1,"type":"a","message":"m","created_at":"t","step_id":"s"}')?.step_id, "s");
});
