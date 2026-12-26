import assert from "node:assert/strict";
import { test } from "node:test";

import { atLimit, checkNote, memoryErrorMessage, parseMemory, parseMemoryList } from "../src/lib/memory";

const row = (o: Record<string, unknown> = {}) => ({ id: "m1", kind: "note", content: "Reply in Urdu", created_at: "2026-12-19T10:00:00Z", ...o });

test("parseMemory accepts good rows and rejects bad ones", () => {
  assert.equal(parseMemory(row())!.content, "Reply in Urdu");
  for (const bad of [null, "x", [], {}, row({ id: 1 }), row({ kind: "secret" }), row({ content: null }), row({ created_at: 5 })]) assert.equal(parseMemory(bad), null);
});

test("parseMemoryList drops bad items and has safe defaults", () => {
  assert.equal(parseMemoryList({ items: [row(), { x: 1 }, row({ id: "m2", kind: "preference" })], limit: 10, max_content: 100 }).items.length, 2);
  const d = parseMemoryList(null); assert.deepEqual(d, { items: [], limit: 50, maxContent: 500 });
  assert.equal(parseMemoryList({ items: "no", limit: -1, max_content: "x" }).limit, 50);
});

test("checkNote trims and enforces length", () => {
  assert.equal(checkNote("   ", 500), "Write a note first."); assert.equal(checkNote("ok", 500), null);
  assert.equal(checkNote("x".repeat(500), 500), null); assert.match(checkNote("x".repeat(501), 500)!, /under 500/);
  assert.equal(checkNote("  " + "x".repeat(500) + "  ", 500), null);
});

test("atLimit and messages", () => {
  assert.equal(atLimit(49, 50), false); assert.equal(atLimit(50, 50), true);
  assert.match(memoryErrorMessage({ code: "MEMORY_LIMIT" }), /limit/); assert.match(memoryErrorMessage({ code: "NETWORK_ERROR" }), /connection/);
  assert.equal(memoryErrorMessage(new Error("db password=x")), "Something went wrong. Try again.");
});
