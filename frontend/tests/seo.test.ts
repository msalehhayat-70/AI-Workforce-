import assert from "node:assert/strict";
import { test } from "node:test";

import { groupIssues, lengthNote, parseSeo, scoreBand, scoreLabel, severityLabel, statLabel } from "../src/lib/seo";

const good = {
  simulated: false,
  target: "html",
  score: 72,
  title: "Hi",
  issues: [
    { id: "a", severity: "info", message: "Tip one", fix: "do x" },
    { id: "b", severity: "error", message: "Bad one", fix: "do y" },
    { id: "c", severity: "weird", message: "x", fix: "" },
    { id: "", severity: "error", message: "no id", fix: "" },
    "junk",
    { id: "d", severity: "warning", message: "Warn", fix: 5 },
  ],
  stats: { words: 120, images_without_alt: 2, lang: "en", ok: true, nested: { a: 1 }, big: "x".repeat(200), n: NaN },
  keywords: [{ term: "solar", count: 4 }, { term: "", count: 2 }, { term: "bad", count: "x" }, { term: "price", count: -3.7 }],
  suggested_keywords: ["solar", "", 5, "price"],
  suggestions: { title: "Better title", meta_description: "Better description" },
  notes: ["one", "", 3],
  suggestion_source: "llm:m",
};

test("parses a good output and drops junk", () => {
  const v = parseSeo(good)!;
  assert.equal(v.target, "html");
  assert.equal(v.score, 72);
  assert.deepEqual(v.issues.map((i) => i.id), ["a", "b", "d"]);
  assert.equal(v.issues[2]!.fix, "");
  assert.deepEqual(v.stats, [
    { label: "Words", value: "120" },
    { label: "Images without alt text", value: "2" },
    { label: "Lang", value: "en" },
    { label: "Ok", value: "yes" },
  ]);
  assert.deepEqual(v.keywords, [{ term: "solar", count: 4 }, { term: "price", count: 0 }]);
  assert.deepEqual(v.suggestedKeywords, ["solar", "price"]);
  assert.equal(v.suggestedTitle, "Better title");
  assert.deepEqual(v.notes, ["one"]);
  assert.equal(v.suggestionSource, "ai");
});

test("rejects things that are not SEO output", () => {
  for (const bad of [null, undefined, 5, "x", [], {}, { score: "9", target: "html" }, { score: 50, target: "pdf" }, { score: Infinity, target: "html" }]) {
    assert.equal(parseSeo(bad), null);
  }
});

test("score is clamped and rounded; source defaults to rules", () => {
  assert.equal(parseSeo({ score: 140.4, target: "markdown" })!.score, 100);
  assert.equal(parseSeo({ score: -5, target: "markdown" })!.score, 0);
  const v = parseSeo({ score: 80.6, target: "markdown", suggestion_source: "rules" })!;
  assert.equal(v.score, 81);
  assert.equal(v.suggestionSource, "rules");
  assert.deepEqual([v.issues, v.keywords, v.stats, v.notes], [[], [], [], []]);
});

test("issue list is capped", () => {
  const issues = Array.from({ length: 100 }, (_, i) => ({ id: `i${i}`, severity: "info", message: "m", fix: "" }));
  assert.equal(parseSeo({ score: 1, target: "html", issues })!.issues.length, 40);
});

test("score bands and labels", () => {
  assert.deepEqual([100, 85, 84, 60, 59, 0].map(scoreBand), ["good", "good", "fair", "fair", "poor", "poor"]);
  assert.deepEqual([90, 70, 10].map(scoreLabel), ["Good", "Needs work", "Poor"]);
});

test("grouping keeps severity order and skips empty groups", () => {
  const v = parseSeo(good)!;
  const g = groupIssues(v.issues);
  assert.deepEqual(g.map((x) => x.severity), ["error", "warning", "info"]);
  assert.deepEqual(groupIssues(v.issues.filter((i) => i.severity === "info")).map((x) => x.severity), ["info"]);
  assert.deepEqual(groupIssues([]), []);
  assert.deepEqual((["error", "warning", "info"] as const).map(severityLabel), ["Must fix", "Should fix", "Tip"]);
});

test("labels and length notes", () => {
  assert.equal(statLabel("words"), "Words");
  assert.equal(statLabel("some_new_stat"), "Some new stat");
  assert.equal(lengthNote("x".repeat(40), 30, 60), "40 characters");
  assert.equal(lengthNote("short", 30, 60), "5 characters (aim for 30 to 60)");
  assert.equal(lengthNote("é".repeat(70), 30, 60), "70 characters (aim for 30 to 60)");
});
