import assert from "node:assert/strict";
import { test } from "node:test";

import { parseResearch, safeUrl } from "../src/lib/research";

const good = {
  simulated: false,
  summary: "Prices keep falling.",
  findings: [{ claim: "Panels got cheaper", sources: ["S1", "S9"] }, { claim: "Invented", sources: ["S9"] }, { claim: "", sources: ["S1"] }, "junk"],
  gaps: ["No data for Pakistan", "", 5],
  sources: [{ id: "S1", title: "A", url: "https://a.example/x", snippet: "text" }, { id: "S2", title: "B", url: "javascript:alert(1)" }, { id: "", title: "no id" }, null],
};

test("parseResearch keeps only valid sources, findings with a real source, and clean gaps", () => {
  const v = parseResearch(good)!;
  assert.deepEqual(v.sources.map((s) => s.id), ["S1", "S2"]);
  assert.deepEqual(v.findings, [{ claim: "Panels got cheaper", sources: ["S1"] }]);
  assert.deepEqual(v.gaps, ["No data for Pakistan"]);
  assert.equal(v.simulated, false);
});

test("parseResearch returns null for non-research output", () => {
  assert.equal(parseResearch(null), null);
  assert.equal(parseResearch(undefined), null);
  assert.equal(parseResearch({}), null);
  assert.equal(parseResearch({ simulated: true, agent: "content", used_inputs: [] }), null);
  assert.equal(parseResearch({ summary: "s", sources: "no" }), null);
});

test("simulated is true only when the flag is exactly true", () => {
  assert.equal(parseResearch({ ...good, simulated: true })!.simulated, true);
  assert.equal(parseResearch({ ...good, simulated: "true" })!.simulated, false);
  assert.equal(parseResearch({ ...good, simulated: undefined })!.simulated, false);
});

test("safeUrl allows only plain http(s) links", () => {
  assert.equal(safeUrl("https://a.example/x?y=1"), "https://a.example/x?y=1");
  assert.equal(safeUrl("http://a.example/"), "http://a.example/");
  for (const bad of ["javascript:alert(1)", "data:text/html,hi", "file:///etc/passwd", "ftp://a.example", "//a.example", "https://u:p@a.example/", "not a url", "", 5, null]) {
    assert.equal(safeUrl(bad), null, String(bad));
  }
});
