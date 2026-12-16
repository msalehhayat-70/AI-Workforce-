import assert from "node:assert/strict";
import { test } from "node:test";

import { inlineParts, parseContent, toBlocks } from "../src/lib/content";

const good = {
  simulated: false,
  title: "Solar in 2026",
  body: "Panels got cheaper [S1].",
  citations: ["S1"],
  sources: [{ id: "S1", title: "Report", url: "https://a.example/r" }, { id: "", title: "bad" }, null],
  revisions: 1,
  needs_review: false,
  qa: { verdict: "pass", score: 92, issues: [{ severity: "minor", text: "Flat tone" }, { text: "" }, "x"] },
  qa_reviews: [
    { revision_no: 0, verdict: "fail", score: 55, issues: [{ severity: "major", text: "Cost missing" }] },
    { revision_no: 1, verdict: "pass", score: 92, issues: [] },
    { revision_no: 2, verdict: "maybe", score: 50, issues: [] },
    { revision_no: 3, verdict: "pass", score: 500, issues: [] },
  ],
};

test("parseContent reads a valid draft and drops bad rows", () => {
  const v = parseContent(good)!;
  assert.equal(v.title, "Solar in 2026");
  assert.deepEqual(v.sources.map((s) => s.id), ["S1"]);
  assert.deepEqual(v.qa, { verdict: "pass", score: 92, issues: [{ severity: "minor", text: "Flat tone" }] });
  assert.deepEqual(v.reviews.map((r) => [r.revisionNo, r.verdict, r.score]), [[0, "fail", 55], [1, "pass", 92]]);
  assert.equal(v.needsReview, false);
  assert.equal(v.revisions, 1);
});

test("parseContent returns null for other agents' output", () => {
  assert.equal(parseContent(null), null);
  assert.equal(parseContent({ simulated: true, agent: "content", used_inputs: [] }), null);
  assert.equal(parseContent({ title: "t", body: "b" }), null);
  assert.equal(parseContent({ title: "", body: "b", qa: {} }), null);
});

test("needs review is never silently dropped", () => {
  assert.equal(parseContent({ ...good, needs_review: true })!.needsReview, true);
  assert.equal(parseContent({ ...good, qa: { verdict: "fail", score: 40, issues: [] } })!.needsReview, true);
  const unreadable = parseContent({ ...good, qa: { verdict: "maybe", score: 90 }, needs_review: false })!;
  assert.equal(unreadable.needsReview, true);
  assert.equal(unreadable.qa, null);
});

test("simulated only when exactly true", () => {
  assert.equal(parseContent({ ...good, simulated: true })!.simulated, true);
  assert.equal(parseContent({ ...good, simulated: "yes" })!.simulated, false);
});

test("toBlocks handles headings, lists and paragraphs without producing HTML", () => {
  const b = toBlocks("## Key points\n- one\n- two\n\nSome text\nmore text\n\n# Top\n<script>alert(1)</script>");
  assert.deepEqual(b, [
    { kind: "heading", level: 3, text: "Key points" },
    { kind: "list", items: ["one", "two"] },
    { kind: "paragraph", text: "Some text more text" },
    { kind: "heading", level: 2, text: "Top" },
    { kind: "paragraph", text: "<script>alert(1)</script>" },
  ]);
  assert.deepEqual(toBlocks(""), []);
});

test("inlineParts turns only known citations into chips", () => {
  assert.deepEqual(inlineParts("a [S1] b [S9] c [S2]", new Set(["S1", "S2"])), [
    { kind: "text", text: "a " }, { kind: "cite", id: "S1" }, { kind: "text", text: " b [S9] c " }, { kind: "cite", id: "S2" },
  ]);
  assert.deepEqual(inlineParts("no cites", new Set(["S1"])), [{ kind: "text", text: "no cites" }]);
  assert.deepEqual(inlineParts("", new Set()), []);
});
