import assert from "node:assert/strict";
import { test } from "node:test";

import { lineCount, lineLabel, parseDeveloper, toolLabel, statusLabel, summaryLine } from "../src/lib/developer";

const file = (over: Record<string, unknown> = {}) => ({ path: "app.py", language: "python", purpose: "adds", content: "x = 1\n", check: { status: "passed", tool: "python ast", errors: [] }, ...over });

test("parses files and keeps code as plain text", () => {
  const v = parseDeveloper({ simulated: false, files: [file({ content: "<script>alert(1)</script>" })], notes: "n", repaired: true, all_checked_ok: true, needs_review: false, problems: [] })!;
  assert.equal(v.files[0]!.content, "<script>alert(1)</script>");
  assert.equal(v.files[0]!.status, "passed");
  assert.equal(v.allOk, true);
  assert.equal(v.repaired, true);
});

test("drops broken files, rejects empty or non-objects", () => {
  const v = parseDeveloper({ files: [file(), file({ path: "" }), file({ content: 5 }), "junk", null, file({ path: "b.js", check: { status: "weird" } })] })!;
  assert.deepEqual(v.files.map((f) => f.path), ["app.py", "b.js"]);
  assert.equal(v.files[1]!.status, "unchecked");
  for (const bad of [null, 5, "x", [], {}, { files: [] }, { files: "x" }, { files: [file({ path: " " })] }]) assert.equal(parseDeveloper(bad), null);
});

test("a failed file always means needs review, whatever the server flag says", () => {
  const v = parseDeveloper({ all_checked_ok: true, needs_review: false, files: [file({ check: { status: "failed", tool: "t", errors: ["line 1: bad", "", 5] } })] })!;
  assert.equal(v.needsReview, true);
  assert.equal(v.allOk, false);
  assert.deepEqual(v.files[0]!.errors, ["line 1: bad"]);
});

test("unchecked files are not called passed", () => {
  const v = parseDeveloper({ all_checked_ok: false, needs_review: false, files: [file({ path: "README.md", check: { status: "unchecked", tool: "none" } })] })!;
  assert.equal(v.allOk, false);
  assert.equal(summaryLine(v), "1 file: some could not be checked");
});

test("limits: 6 files, 40000 chars", () => {
  const many = Array.from({ length: 9 }, (_, i) => file({ path: `f${i}.py` }));
  assert.equal(parseDeveloper({ files: many })!.files.length, 6);
  assert.equal(parseDeveloper({ files: [file({ content: "x".repeat(50_000) })] })!.files[0]!.content.length, 40_000);
});

test("labels, lines, summary", () => {
  assert.deepEqual((["passed", "failed", "unchecked"] as const).map(statusLabel), ["Syntax OK", "Syntax error", "Not checked"]);
  assert.deepEqual(["", "a", "a\n", "a\nb", "a\n\n"].map(lineCount), [0, 1, 1, 2, 2]);
  const ok = parseDeveloper({ all_checked_ok: true, repaired: true, files: [file(), file({ path: "b.py" })] })!;
  assert.equal(summaryLine(ok), "2 files: all passed the syntax check after one fix");
  const rv = parseDeveloper({ needs_review: true, files: [file()] })!;
  assert.equal(summaryLine(rv), "1 file: needs your review");
});

test("line label is singular for one line; tool label hidden when nothing was checked", () => {
  assert.deepEqual(["a", "a\nb", ""].map(lineLabel), ["1 line", "2 lines", "0 lines"]);
  assert.equal(toolLabel({ status: "passed", tool: "python ast" }), "Checked with python ast");
  assert.equal(toolLabel({ status: "unchecked", tool: "none" }), "");
  assert.equal(toolLabel({ status: "passed", tool: "none" }), "");
  assert.equal(toolLabel({ status: "failed", tool: "" }), "");
});
