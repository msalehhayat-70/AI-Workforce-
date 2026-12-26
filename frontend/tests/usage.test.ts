import assert from "node:assert/strict";
import { test } from "node:test";

import { agentLabel, averagePerTask, dailySpec, formatTokens, hasUsage, parseUsage, shortDate, usageErrorMessage } from "../src/lib/usage";

const raw = (over: Record<string, unknown> = {}) => ({
  days: 7, from: "2026-12-13", to: "2026-12-19",
  totals: { cost_usd: 1.5, calls: 4, tasks_with_usage: 2, input_tokens: 2500, output_tokens: 500 },
  by_day: [{ date: "2026-12-18", cost_usd: 0, calls: 0 }, { date: "2026-12-19", cost_usd: 1.5, calls: 4 }],
  by_model: [{ provider: "gemini", model: "g-flash", cost_usd: 1.5, calls: 4, input_tokens: 2500, output_tokens: 500, share: 100 }],
  by_agent: [{ agent: "data_analyst", cost_usd: 1.5, calls: 4, share: 100 }],
  tasks: { total: 3, by_status: { completed: 2, running: 1 } }, ...over,
});

test("parseUsage maps a good response", () => {
  const u = parseUsage(raw())!;
  assert.equal(u.totals.cost, 1.5); assert.equal(u.totals.tasks, 2); assert.equal(u.byDay.length, 2);
  assert.equal(u.byModel[0]!.model, "g-flash"); assert.equal(u.byAgent[0]!.agent, "data_analyst"); assert.equal(u.taskTotal, 3); assert.equal(u.byStatus["running"], 1);
});

test("parseUsage rejects shapes it cannot chart", () => {
  for (const bad of [null, "x", [], {}, raw({ totals: null }), raw({ by_day: "no" }), raw({ by_day: [] }), raw({ by_day: [{ date: "yesterday", cost_usd: 1 }] })]) assert.equal(parseUsage(bad), null);
});

test("parseUsage clamps junk numbers and drops bad rows", () => {
  const u = parseUsage(raw({
    totals: { cost_usd: -3, calls: "x", tasks_with_usage: NaN, input_tokens: Infinity, output_tokens: 5 },
    by_model: [{ model: 5 }, { provider: 7, model: "m", cost_usd: "a", share: 900 }, null],
    by_agent: [{ nope: 1 }, { agent: "seo", share: -5, cost_usd: 2 }],
  }))!;
  assert.deepEqual(u.totals, { cost: 0, calls: 0, tasks: 0, inputTokens: 0, outputTokens: 5 });
  assert.equal(u.byModel.length, 1); assert.equal(u.byModel[0]!.provider, "unknown"); assert.equal(u.byModel[0]!.share, 100);
  assert.equal(u.byAgent.length, 1); assert.equal(u.byAgent[0]!.share, 0);
});

test("dailySpec makes one point per day with short labels", () => {
  const s = dailySpec(parseUsage(raw())!);
  assert.equal(s.kind, "line"); assert.deepEqual(s.data, [{ label: "Dec 18", value: 0 }, { label: "Dec 19", value: 1.5 }]);
});

test("shortDate is timezone-proof and tolerant", () => {
  assert.equal(shortDate("2026-01-05"), "Jan 5"); assert.equal(shortDate("2026-12-31"), "Dec 31"); assert.equal(shortDate("garbage"), "garbage");
});

test("labels, tokens, average, empty", () => {
  assert.equal(agentLabel("data_analyst"), "Data Analyst"); assert.equal(agentLabel("other"), "Other"); assert.equal(agentLabel("zzz"), "zzz");
  assert.equal(formatTokens(999), "999"); assert.equal(formatTokens(1500), "1.5k"); assert.equal(formatTokens(2_400_000), "2.4M");
  const u = parseUsage(raw())!;
  assert.equal(averagePerTask(u), 0.75); assert.equal(hasUsage(u), true);
  const z = parseUsage(raw({ totals: { cost_usd: 0, calls: 0, tasks_with_usage: 0, input_tokens: 0, output_tokens: 0 } }))!;
  assert.equal(averagePerTask(z), null); assert.equal(hasUsage(z), false);
});

test("error messages never leak details", () => {
  assert.match(usageErrorMessage({ code: "NETWORK_ERROR" }), /connection/); assert.equal(usageErrorMessage(new Error("SQL boom")), "Could not load usage. Try again.");
});
