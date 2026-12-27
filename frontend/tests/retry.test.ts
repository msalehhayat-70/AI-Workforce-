import assert from "node:assert/strict";
import { test } from "node:test";

import { canRetry, checkBudgetInput, failedOnBudget, keptLine, keptSteps, MAX_BUDGET, retryErrorMessage, suggestedBudget } from "../src/lib/retry";

test("only a failed task can be retried", () => {
  assert.equal(canRetry("failed"), true);
  for (const s of ["queued", "planning", "running", "completed", "cancelled", "needs_review", "waiting_input", "", "FAILED"]) assert.equal(canRetry(s), false);
});

test("budget failure is detected from the safe server message only", () => {
  assert.equal(failedOnBudget({ error: "The task reached its budget limit, so it was stopped." }), true);
  assert.equal(failedOnBudget({ error: "One of the steps failed." }), false);
  assert.equal(failedOnBudget({ message: "budget" }), false);
  assert.equal(failedOnBudget({ error: 5 }), false);
  assert.equal(failedOnBudget(null), false);
  assert.equal(failedOnBudget(undefined), false);
});

test("suggested budget doubles on budget failure, is capped, otherwise stays", () => {
  assert.equal(suggestedBudget(0.5, true), 1);
  assert.equal(suggestedBudget(0.5, false), 0.5);
  assert.equal(suggestedBudget(15, true), MAX_BUDGET);
  assert.equal(suggestedBudget(20, true), 20);
  assert.equal(suggestedBudget(0.333, true), 0.67);
  assert.equal(suggestedBudget(0, true), 1);
  assert.equal(suggestedBudget(NaN, false), 0.5);
  assert.equal(suggestedBudget(-3, true), 1);
});

test("budget input rules", () => {
  assert.deepEqual(checkBudgetInput("", 0.5), { ok: true, value: null });
  assert.deepEqual(checkBudgetInput("   ", 0.5), { ok: true, value: null });
  assert.deepEqual(checkBudgetInput("0.50", 0.5), { ok: true, value: null }); // wahi budget: kuch bhejne ki zaroorat nahi
  assert.deepEqual(checkBudgetInput("1", 0.5), { ok: true, value: 1 });
  assert.deepEqual(checkBudgetInput("$1.25", 0.5), { ok: true, value: 1.25 });
  assert.deepEqual(checkBudgetInput(" 20 ", 0.5), { ok: true, value: 20 });
  assert.deepEqual(checkBudgetInput("0.1234", 0.1), { ok: true, value: 0.1234 });
  for (const bad of ["abc", "1,5", "1.", ".5", "-1", "1e3", "1.23456", "0x10", "1 2", "NaN", "Infinity"]) assert.equal(checkBudgetInput(bad, 0.5).ok, false, bad);
  const zero = checkBudgetInput("0", 0.5);
  assert.equal(zero.ok === false && /more than \$0/.test(zero.message), true);
  const big = checkBudgetInput("20.01", 0.5);
  assert.equal(big.ok === false && /at most \$20/.test(big.message), true);
  const low = checkBudgetInput("0.25", 0.5);
  assert.equal(low.ok === false && /not lower/.test(low.message), true);
});

test("error messages are plain and specific", () => {
  assert.match(retryErrorMessage(409, "TASK_NOT_RETRYABLE"), /not failed any more/);
  assert.match(retryErrorMessage(429, "TOO_MANY_ACTIVE_TASKS"), /too many active tasks/);
  assert.match(retryErrorMessage(429, "RATE_LIMITED"), /too often/);  // pehle ghalat taur par "active tasks" kehta tha
  assert.match(retryErrorMessage(422, "VALIDATION_ERROR"), /budget is not allowed/);
  assert.match(retryErrorMessage(500, "X"), /Could not retry/);
  assert.match(retryErrorMessage(0, ""), /Could not retry/);
});

test("kept steps are counted and explained", () => {
  const steps = [{ status: "completed" }, { status: "completed" }, { status: "failed" }, { status: "skipped" }];
  assert.deepEqual(keptSteps(steps), { done: 2, total: 4 });
  assert.equal(keptLine({ done: 2, total: 4 }), "2 of 4 steps already finished and will be kept. 2 will run.");
  assert.equal(keptLine({ done: 1, total: 1 }), "1 of 1 step already finished and will be kept. 0 will run.");
  assert.equal(keptLine({ done: 0, total: 3 }), "No step had finished, so every step will run.");
  assert.equal(keptLine({ done: 0, total: 0 }), "The plan will be made again from the start.");
  assert.deepEqual(keptSteps([]), { done: 0, total: 0 });
});
