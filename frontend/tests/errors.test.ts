import assert from "node:assert/strict";
import { test } from "node:test";

import { approvalErrorMessage } from "../src/lib/approvals";
import { isRateLimited, RATE_LIMITED_MESSAGE } from "../src/lib/errors";
import { memoryErrorMessage } from "../src/lib/memory";
import { reportErrorMessage } from "../src/lib/report";
import { retryErrorMessage } from "../src/lib/retry";
import { usageErrorMessage } from "../src/lib/usage";

test("isRateLimited recognises our code and a bare 429", () => {
  assert.equal(isRateLimited(429, "RATE_LIMITED"), true); assert.equal(isRateLimited(429, "UNKNOWN"), true);
  assert.equal(isRateLimited(200, "RATE_LIMITED"), true); assert.equal(isRateLimited(409, "UNKNOWN"), false); assert.equal(isRateLimited(500, "INTERNAL_ERROR"), false);
});

test("every page's error mapper gives the same plain rate-limit message", () => {
  assert.equal(approvalErrorMessage(429, "RATE_LIMITED"), RATE_LIMITED_MESSAGE);
  assert.equal(reportErrorMessage(429, "RATE_LIMITED"), RATE_LIMITED_MESSAGE);
  assert.equal(retryErrorMessage(429, "RATE_LIMITED"), RATE_LIMITED_MESSAGE);
  assert.equal(memoryErrorMessage({ code: "RATE_LIMITED" }), RATE_LIMITED_MESSAGE);
  assert.equal(usageErrorMessage({ code: "RATE_LIMITED" }), RATE_LIMITED_MESSAGE);
});

test("the active-task cap keeps its own message even though it is also a 429", () => {
  assert.match(retryErrorMessage(429, "TOO_MANY_ACTIVE_TASKS"), /too many active tasks/);
  assert.doesNotMatch(RATE_LIMITED_MESSAGE, /active tasks/);
});
