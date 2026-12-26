import assert from "node:assert/strict";
import { test } from "node:test";

import { MAX_REQUEST, MIN_REQUEST, needsConfirm, templateById, templateFromSearch, TEMPLATES } from "../src/lib/templates";

test("every template is a valid request and has unique id", () => {
  assert.equal(new Set(TEMPLATES.map((t) => t.id)).size, TEMPLATES.length);
  for (const t of TEMPLATES) {
    assert.ok(t.request.trim().length >= MIN_REQUEST && t.request.length <= MAX_REQUEST, t.id);
    assert.ok(Number(t.budget) > 0 && Number(t.budget) <= 5, t.id);
    assert.ok(t.title && t.summary && t.agents.length > 0, t.id);
  }
});

test("templateFromSearch accepts known ids only", () => {
  assert.equal(templateFromSearch("?template=seo-audit")!.id, "seo-audit");
  for (const bad of ["", "?template=", "?template=nope", "?template=__proto__", "?template=seo-audit%00", "?x=1"]) assert.equal(templateFromSearch(bad), undefined);
  assert.equal(templateById(null), undefined);
});

test("needsConfirm protects what the user wrote", () => {
  const t = TEMPLATES[0]!;
  assert.equal(needsConfirm("", t), false); assert.equal(needsConfirm("   \n", t), false);
  assert.equal(needsConfirm(t.request, t), false); assert.equal(needsConfirm("  " + t.request + "  ", t), false);
  assert.equal(needsConfirm("my own text", t), true); assert.equal(needsConfirm(t.request + " edited", t), true); assert.equal(needsConfirm("my text", undefined), true);
});
