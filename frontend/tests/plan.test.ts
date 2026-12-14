import assert from "node:assert/strict";
import { test } from "node:test";

import type { TaskStep } from "../src/api/tasks";
import { agentColorVar, agentLabel, dependsLabel, orderSteps, parsePlan, sourceLabel, stepStatusLabel } from "../src/lib/plan";

const step = (key: string, agent = "research"): TaskStep => ({ id: `id-${key}`, step_key: key, agent, instruction: "x", status: "pending", depends_on: [] });

test("parsePlan reads a valid plan", () => {
  const p = parsePlan({ goal: "Write a post", deliverable: "A post", success_criteria: ["a", "b"], source: "rules", steps: [{}, {}] });
  assert.deepEqual(p, { goal: "Write a post", deliverable: "A post", successCriteria: ["a", "b"], source: "rules", stepCount: 2 });
});

test("parsePlan returns null for missing or malformed plans", () => {
  assert.equal(parsePlan(null), null);
  assert.equal(parsePlan({}), null);
  assert.equal(parsePlan({ goal: "  " }), null);
  assert.equal(parsePlan({ goal: 5 }), null);
});

test("parsePlan tolerates wrong field types", () => {
  const p = parsePlan({ goal: "g", success_criteria: "nope", steps: "nope", deliverable: 3, source: null });
  assert.deepEqual(p, { goal: "g", deliverable: "", successCriteria: [], source: "", stepCount: 0 });
  assert.deepEqual(parsePlan({ goal: "g", success_criteria: ["ok", 1, "", null] })?.successCriteria, ["ok"]);
});

test("sourceLabel explains where the plan came from", () => {
  assert.match(sourceLabel("rules"), /no AI model/);
  assert.equal(sourceLabel("llm:gemini-x"), "AI model gemini-x");
  assert.equal(sourceLabel(""), "Unknown");
});

test("agent labels and colours, including data_analyst", () => {
  assert.equal(agentLabel("data_analyst"), "Data analyst");
  assert.equal(agentLabel("mystery"), "mystery");
  assert.equal(agentColorVar("data_analyst"), "var(--agent-data)");
  assert.equal(agentColorVar("seo"), "var(--agent-seo)");
  assert.equal(agentColorVar("mystery"), "var(--agent-manager)");
});

test("a pending step of a finished task is Not run, not Waiting", () => {
  assert.equal(stepStatusLabel("pending", "queued"), "Waiting");
  assert.equal(stepStatusLabel("pending", "running"), "Waiting");
  assert.equal(stepStatusLabel("pending", "completed"), "Not run");
  assert.equal(stepStatusLabel("pending", "failed"), "Not run");
  assert.equal(stepStatusLabel("pending", "cancelled"), "Not run");
  assert.equal(stepStatusLabel("completed", "completed"), "Done");
  assert.equal(stepStatusLabel("weird", "running"), "weird");
});

test("a completed step of a demo task is Simulated, never Done", () => {
  assert.equal(stepStatusLabel("completed", "completed", true), "Simulated");
  assert.equal(stepStatusLabel("completed", "completed", false), "Done");
  assert.equal(stepStatusLabel("skipped", "failed", true), "Skipped");
  assert.equal(stepStatusLabel("failed", "failed", true), "Failed");
  assert.equal(stepStatusLabel("pending", "completed", true), "Not run");
});

test("dependsLabel", () => {
  assert.equal(dependsLabel([]), "");
  assert.equal(dependsLabel(["s1", "s2"]), "after s1, s2");
  assert.equal(dependsLabel([1, null, "s3"]), "after s3");
});

test("orderSteps follows the plan, not the API order", () => {
  const raw = { steps: [{ id: "s1" }, { id: "s2" }, { id: "s3" }] };
  const out = orderSteps([step("s3"), step("s1"), step("s2")], raw);
  assert.deepEqual(out.map((s) => s.step_key), ["s1", "s2", "s3"]);
});

test("orderSteps puts unknown steps last and does not change the input", () => {
  const input = [step("zz"), step("s2"), step("s1")];
  const out = orderSteps(input, { steps: [{ id: "s1" }, { id: "s2" }] });
  assert.deepEqual(out.map((s) => s.step_key), ["s1", "s2", "zz"]);
  assert.deepEqual(input.map((s) => s.step_key), ["zz", "s2", "s1"]);
  assert.deepEqual(orderSteps(input, null).map((s) => s.step_key), ["zz", "s2", "s1"]);
});
