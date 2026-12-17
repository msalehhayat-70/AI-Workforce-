import assert from "node:assert/strict";
import { test } from "node:test";

import { columnSummary, narrativeLabel, parseAnalysis } from "../src/lib/analysis";

const good = {
  simulated: false,
  dataset: { filename: "sales.csv", rows: 6, columns: 3, delimiter: ",", ragged_rows: 1 },
  columns: [
    { name: "units", type: "number", count: 6, missing: 0, distinct: 5, stats: { sum: 45, mean: 7.5, median: 7.5, min: 2, max: 12, std: 3.2711 } },
    { name: "region", type: "text", count: 6, missing: 0, distinct: 3, top: [{ value: "North", count: 3 }] },
    { name: "day", type: "date", count: 6, missing: 0, distinct: 6, stats: { min: "2026-01-01", max: "2026-03-25", span_days: 84 } },
    { name: "id", type: "text", count: 6, missing: 0, distinct: 6, identifier: true },
    { name: "", type: "text" },
    { name: "x", type: "weird" },
  ],
  facts: [{ id: "F1", text: "units: total 45" }, { id: "F2", text: "North is 22" }, { id: "", text: "no id" }],
  summary: "The file has 6 rows.",
  insights: [
    { text: "Units total 45.", facts: ["F1"] },
    { text: "Invented.", facts: ["F9"] },
    { text: "Uncited.", facts: [] },
    { text: "", facts: ["F1"] },
    "junk",
    { text: "Two facts.", facts: ["F1", "F2", "F9", 3] },
  ],
  charts: [
    { id: "group", type: "bar", title: "Total units by region", x_label: "region", y_label: "Total units", data: [{ label: "North", value: 22 }, { label: "East", value: 15 }, { label: "bad", value: "x" }, { label: "inf", value: Infinity }] },
    { id: "h", type: "histogram", title: "Distribution", data: [{ label: "2–4", value: 1 }] },
    { id: "t", type: "line", title: "Trend", data: [] },
    { id: "p", type: "pie", title: "Pie", data: [{ label: "a", value: 1 }] },
    { id: "", type: "bar", title: "no id", data: [{ label: "a", value: 1 }] },
    "junk",
  ],
  notes: ["Note one", "", 5],
  narrative_source: "llm:gemini-x",
};

test("parseAnalysis keeps only valid, cited, finite data", () => {
  const v = parseAnalysis(good)!;
  assert.equal(v.filename, "sales.csv");
  assert.deepEqual([v.rows, v.columnCount, v.raggedRows, v.simulated], [6, 3, 1, false]);
  assert.deepEqual(v.facts.map((f) => f.id), ["F1", "F2"]);
  assert.deepEqual(v.insights.map((i) => i.text), ["Units total 45.", "Two facts."]);
  assert.deepEqual(v.insights[1]!.facts, ["F1", "F2"]);
  assert.deepEqual(v.charts.map((c) => c.id), ["group", "h"]);
  assert.deepEqual(v.charts[0]!.data, [{ label: "North", value: 22 }, { label: "East", value: 15 }]);
  assert.equal(v.charts[1]!.yLabel, "");
  assert.deepEqual(v.columns.map((c) => c.name), ["units", "region", "day", "id"]);
  assert.deepEqual(v.notes, ["Note one"]);
  assert.equal(v.narrativeSource, "llm:gemini-x");
});

test("parseAnalysis returns null for anything that is not an analysis", () => {
  assert.equal(parseAnalysis(null), null);
  assert.equal(parseAnalysis(undefined), null);
  assert.equal(parseAnalysis({}), null);
  assert.equal(parseAnalysis({ summary: "x", sources: [] }), null); // research output
  assert.equal(parseAnalysis({ ...good, dataset: { filename: "" } }), null);
  assert.equal(parseAnalysis({ ...good, insights: "nope" }), null);
  assert.equal(parseAnalysis({ ...good, charts: undefined }), null);
});

test("parseAnalysis caps points and charts", () => {
  const many = { id: "m", type: "line", title: "Many", data: Array.from({ length: 500 }, (_, i) => ({ label: String(i), value: i })) };
  const v = parseAnalysis({ ...good, charts: [many, many, many, many, many, many, many] })!;
  assert.equal(v.charts.length, 5);
  assert.equal(v.charts[0]!.data.length, 60);
});

test("parseAnalysis is safe against hostile strings (kept as plain text, never interpreted)", () => {
  const v = parseAnalysis({ ...good, summary: "<img src=x onerror=alert(1)>" })!;
  assert.equal(v.summary, "<img src=x onerror=alert(1)>"); // React text node: escaped when rendered
});

test("narrativeLabel and columnSummary are human readable", () => {
  assert.match(narrativeLabel("rules"), /fixed rules/);
  assert.match(narrativeLabel("llm:gemini-x"), /gemini-x.*checked against your file/);
  const v = parseAnalysis(good)!;
  assert.equal(columnSummary(v.columns[0]!), "mean 7.5, range 2 to 12");
  assert.equal(columnSummary(v.columns[1]!), "3 distinct values");
  assert.equal(columnSummary(v.columns[2]!), "2026-01-01 to 2026-03-25");
  assert.equal(columnSummary(v.columns[3]!), "Identifier (not analysed)");
});
