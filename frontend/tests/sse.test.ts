import assert from "node:assert/strict";
import { test } from "node:test";

import { SseParser } from "../src/lib/sse";

const all = (chunks: string[]) => {
  const p = new SseParser();
  return chunks.flatMap((c) => p.push(c));
};

test("parses one message with id, event and data", () => {
  const m = all(["id: 7\nevent: task_event\ndata: {\"a\":1}\n\n"]);
  assert.deepEqual(m, [{ event: "task_event", data: '{"a":1}', id: "7" }]);
});

test("a message split at any byte boundary parses the same", () => {
  const raw = "id: 12\nevent: progress\ndata: {\"status\":\"running\"}\n\nevent: end\ndata: {}\n\n";
  const whole = all([raw]);
  for (let i = 1; i < raw.length; i++) assert.deepEqual(all([raw.slice(0, i), raw.slice(i)]), whole, `split at ${i}`);
  assert.equal(whole.length, 2);
});

test("handles CRLF, even when \\r and \\n arrive in different chunks", () => {
  const m = all(["event: end\r", "\ndata: {}\r\n", "\r\n"]);
  assert.deepEqual(m, [{ event: "end", data: "{}", id: null }]);
});

test("comments (heartbeat) and retry are not messages", () => {
  const p = new SseParser();
  assert.deepEqual(p.push(": ping\n\nretry: 3000\n\n"), []);
  assert.equal(p.retryMs, 3000);
});

test("multi-line data is joined with newline; missing space after colon is fine", () => {
  assert.deepEqual(all(["data:a\ndata: b\n\n"]), [{ event: "message", data: "a\nb", id: null }]);
});

test("event name does not leak into the next message", () => {
  const m = all(["event: a\ndata: 1\n\ndata: 2\n\n"]);
  assert.deepEqual(m.map((x) => x.event), ["a", "message"]);
});

test("a blank line with no data produces nothing and resets the event name", () => {
  const m = all(["event: x\n\ndata: 1\n\n"]);
  assert.deepEqual(m, [{ event: "message", data: "1", id: null }]);
});

test("id containing NUL is ignored; non-numeric retry is ignored", () => {
  const p = new SseParser();
  const m = p.push("id: a\0b\ndata: 1\n\nretry: soon\n\n");
  assert.equal(m[0]!.id, null);
  assert.equal(p.retryMs, null);
});

test("incomplete trailing message is held back, not emitted", () => {
  const p = new SseParser();
  assert.deepEqual(p.push("event: x\ndata: 1\n"), []);
  assert.equal(p.push("\n").length, 1);
});
