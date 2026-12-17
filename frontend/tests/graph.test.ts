import assert from "node:assert/strict";
import { test } from "node:test";

import type { TaskEvent, TaskStep } from "../src/api/tasks";
import { edgeState, layoutGraph, runningCount } from "../src/lib/graph";
import { buildTimeline, formatSeconds } from "../src/lib/timeline";

const step = (key: string, deps: unknown[] = [], agent = "research", status = "pending"): TaskStep => ({
  id: "id-" + key, step_key: key, agent, instruction: "x", status, depends_on: deps,
});

test("level = longest path; independent steps share a column", () => {
  const g = layoutGraph([step("s1"), step("s2"), step("s3", ["s1", "s2"], "content"), step("s4", ["s3"], "seo")]);
  const lv = Object.fromEntries(g.nodes.map((n) => [n.key, n.level]));
  assert.deepEqual(lv, { s1: 0, s2: 0, s3: 1, s4: 2 });
  assert.equal(g.nodes.find((n) => n.key === "s1")!.x, g.nodes.find((n) => n.key === "s2")!.x);
  assert.notEqual(g.nodes.find((n) => n.key === "s1")!.y, g.nodes.find((n) => n.key === "s2")!.y);
  assert.equal(g.edges.length, 3);
});

test("a diamond takes the longest path, not the shortest", () => {
  const g = layoutGraph([step("a"), step("b", ["a"]), step("c", ["a", "b"])]);
  assert.equal(g.nodes.find((n) => n.key === "c")!.level, 2);
});

test("unknown and self dependencies are ignored; duplicate deps give one edge", () => {
  const g = layoutGraph([step("a", ["ghost", "a", 5, null]), step("b", ["a", "a"])]);
  assert.equal(g.edges.length, 1);
  assert.equal(g.nodes.find((n) => n.key === "a")!.level, 0);
});

test("a dependency cycle does not crash or loop forever", () => {
  const g = layoutGraph([step("a", ["b"]), step("b", ["a"])]);
  assert.equal(g.nodes.length, 2);
});

test("empty plan gives an empty layout", () => {
  assert.deepEqual(layoutGraph([]), { nodes: [], edges: [], width: 0, height: 0 });
});

test("edges run from the right side of the source to the left side of the target", () => {
  const g = layoutGraph([step("a"), step("b", ["a"])]);
  const e = g.edges[0]!;
  const a = g.nodes.find((n) => n.key === "a")!;
  const b = g.nodes.find((n) => n.key === "b")!;
  assert.ok(e.x1 > a.x && e.x2 === b.x && e.x2 > e.x1);
  assert.ok(g.width >= b.x && g.height > 0);
});

test("runningCount and edgeState", () => {
  assert.equal(runningCount([step("a", [], "x", "running"), step("b", [], "x", "running"), step("c")]), 2);
  const st = new Map([["a", "completed"], ["b", "running"], ["c", "completed"], ["d", "pending"]]);
  assert.equal(edgeState("a", "b", st), "active");
  assert.equal(edgeState("a", "c", st), "done");
  assert.equal(edgeState("a", "d", st), "done");
  assert.equal(edgeState("b", "d", st), "idle");
});

// ---- timeline ------------------------------------------------------------------------------------------------------------
let n = 0;
const at = (s: number) => new Date(Date.UTC(2026, 11, 11, 10, 0, s)).toISOString();
const e = (type: string, key: string, s: number): TaskEvent => ({ id: ++n, type, message: "m", created_at: at(s), step_id: "id-" + key });
const T = (s: number) => Date.UTC(2026, 11, 11, 10, 0, s);

test("parallel steps overlap: rows start together and the timeline says parallel", () => {
  const steps = [step("s1", [], "research", "completed"), step("s2", [], "data_analyst", "completed"), step("s3", ["s1", "s2"], "content", "completed")];
  const tl = buildTimeline([e("step_started", "s1", 0), e("step_started", "s2", 1), e("step_completed", "s1", 5), e("step_completed", "s2", 7), e("step_started", "s3", 8), e("step_completed", "s3", 10)], steps, T(20));
  assert.equal(tl.parallel, true);
  assert.equal(tl.spanSeconds, 10);
  const [r1, r2, r3] = tl.rows;
  assert.equal(r1!.left, 0); assert.equal(r1!.width, 50);
  assert.equal(r2!.left, 10); assert.equal(r2!.width, 60);
  assert.equal(r3!.left, 80);
  assert.equal(r1!.seconds, 5);
});

test("sequential steps are not reported as parallel", () => {
  const steps = [step("s1", [], "research", "completed"), step("s2", ["s1"], "content", "completed")];
  const tl = buildTimeline([e("step_started", "s1", 0), e("step_completed", "s1", 3), e("step_started", "s2", 3), e("step_completed", "s2", 6)], steps, T(9));
  assert.equal(tl.parallel, false);
});

test("an earlier long step that overlaps a later one is still parallel (not just neighbours)", () => {
  const steps = [step("a", [], "x", "completed"), step("b", [], "x", "completed"), step("c", [], "x", "completed")];
  const tl = buildTimeline([e("step_started", "a", 0), e("step_completed", "a", 10), e("step_started", "b", 1), e("step_completed", "b", 2), e("step_started", "c", 5), e("step_completed", "c", 6)], steps, T(20));
  assert.equal(tl.parallel, true);
});

test("a running step grows with `now`; its bar is open", () => {
  const steps = [step("s1", [], "research", "running")];
  const evs = [e("step_started", "s1", 0)];
  const a = buildTimeline(evs, steps, T(4));
  const b = buildTimeline(evs, steps, T(8));
  assert.equal(a.rows[0]!.open, true);
  assert.equal(a.rows[0]!.seconds, 4);
  assert.equal(b.rows[0]!.seconds, 8);
});

test("a skipped step is a marker, a failed step keeps its bar", () => {
  const steps = [step("s1", [], "research", "failed"), step("s2", ["s1"], "content", "skipped")];
  const tl = buildTimeline([e("step_started", "s1", 0), e("step_failed", "s1", 4), e("step_skipped", "s2", 4)], steps, T(9));
  assert.equal(tl.rows[0]!.marker, false);
  assert.equal(tl.rows[1]!.marker, true);
  assert.equal(tl.rows[1]!.width, 0);
});

test("events without a known step, bad dates and no events are ignored safely", () => {
  const steps = [step("s1")];
  const junk: TaskEvent[] = [
    { id: 1, type: "step_started", message: "m", created_at: at(0), step_id: null },
    { id: 2, type: "step_started", message: "m", created_at: at(0), step_id: "other-task-step" },
    { id: 3, type: "step_started", message: "m", created_at: "not a date", step_id: "id-s1" },
  ];
  assert.deepEqual(buildTimeline(junk, steps, T(5)), { rows: [], spanSeconds: 0, parallel: false });
  assert.deepEqual(buildTimeline([], steps, T(5)), { rows: [], spanSeconds: 0, parallel: false });
});

test("very short steps stay visible; duplicate started events keep the first", () => {
  const steps = [step("s1", [], "research", "completed"), step("s2", [], "seo", "completed")];
  const tl = buildTimeline([e("step_started", "s1", 0), e("step_started", "s1", 5), e("step_completed", "s1", 1), e("step_started", "s2", 0), e("step_completed", "s2", 100)], steps, T(200));
  assert.ok(tl.rows[0]!.width >= 1.5);
  assert.equal(tl.rows[0]!.seconds, 1);
});

test("formatSeconds", () => {
  assert.deepEqual([0.2, 4.4, 59.6, 61, 125].map(formatSeconds), ["<1s", "4s", "60s", "1m 1s", "2m 5s"]);
});
