import assert from "node:assert/strict";
import { test } from "node:test";

import { formatAxis, formatFull, labelEvery, nearestIndex, niceScale, project, shorten, visibleLabels } from "../src/lib/chart";

test("niceScale gives clean ticks starting at zero", () => {
  const s = niceScale(0, 22);
  assert.equal(s.min, 0);
  assert.ok(s.max >= 22);
  assert.deepEqual(s.ticks, [0, 10, 20, 30]);
});

test("niceScale covers the data for many ranges and always starts at 0 for positive data", () => {
  for (const hi of [0.3, 1, 7, 45, 99, 123, 1500, 98765, 4_200_000]) {
    const s = niceScale(0, hi);
    assert.equal(s.min, 0, String(hi));
    assert.ok(s.max >= hi, `${s.max} < ${hi}`);
    assert.ok(s.ticks.length >= 2 && s.ticks.length <= 8, `${hi}: ${s.ticks.length} ticks`);
    assert.equal(s.ticks[0], 0);
    assert.equal(s.ticks[s.ticks.length - 1], s.max);
  }
});

test("niceScale handles negatives, a single value and nonsense", () => {
  const neg = niceScale(-30, 12);
  assert.ok(neg.min <= -30 && neg.max >= 12 && neg.ticks.includes(0));
  const flat = niceScale(5, 5);
  assert.ok(flat.max > flat.min);
  assert.deepEqual(niceScale(NaN, 3).ticks, [0, 1]);
  const zero = niceScale(0, 0);
  assert.ok(zero.max > zero.min);
});

test("niceScale has no floating point noise in its ticks", () => {
  for (const t of niceScale(0, 0.7).ticks) assert.equal(String(t).length <= 5, true, String(t));
});

test("formatAxis: full under 10,000, compact above", () => {
  assert.equal(formatAxis(0), "0");
  assert.equal(formatAxis(1250), "1,250");
  assert.equal(formatAxis(9999), "9,999");
  assert.equal(formatAxis(10_000), "10K");
  assert.equal(formatAxis(12_500), "12.5K");
  assert.equal(formatAxis(1_500_000), "1.5M");
  assert.equal(formatAxis(2_000_000_000), "2B");
  assert.equal(formatAxis(-2500), "-2,500");
  assert.equal(formatAxis(0.25), "0.25");
});

test("formatFull keeps up to 4 decimals and no trailing zeros", () => {
  assert.equal(formatFull(1234.5), "1,234.5");
  assert.equal(formatFull(3.27108), "3.2711");
  assert.equal(formatFull(22), "22");
  assert.equal(formatFull(-0), "0");
  assert.equal(formatFull(NaN), "");
});

test("shorten cuts long labels with an ellipsis", () => {
  assert.equal(shorten("North", 10), "North");
  assert.equal(shorten("A very long category name", 10), "A very lo…");
  assert.equal(shorten("  spaced  ", 20), "spaced");
  assert.equal(shorten("abcdef", 1).length >= 1, true);
});

test("project maps values to pixels, with flip for y", () => {
  const s = niceScale(0, 100);
  assert.equal(project(0, s, 200), 0);
  assert.equal(project(100, s, 200), 200);
  assert.equal(project(50, s, 200), 100);
  assert.equal(project(0, s, 200, true), 200);
  assert.equal(project(100, s, 200, true), 0);
});

test("labelEvery thins labels that would collide", () => {
  assert.equal(labelEvery(8, 70, 66), 1);
  assert.equal(labelEvery(8, 40, 66), 2);
  assert.equal(labelEvery(24, 20, 60), 3);
  assert.equal(labelEvery(1, 10, 100), 1);
});

test("nearestIndex finds the closest point", () => {
  const xs = [0, 10, 20, 100];
  assert.equal(nearestIndex(-5, xs), 0);
  assert.equal(nearestIndex(14, xs), 1);
  assert.equal(nearestIndex(16, xs), 2);
  assert.equal(nearestIndex(500, xs), 3);
});

test("visibleLabels always keeps the last label and drops a neighbour that would collide with it", () => {
  assert.deepEqual(visibleLabels(8, 1), [0, 1, 2, 3, 4, 5, 6, 7]);
  assert.deepEqual(visibleLabels(8, 2), [0, 2, 4, 7]); // 6 hat gaya, 7 aakhri hai
  assert.deepEqual(visibleLabels(40, 6), [0, 6, 12, 18, 24, 30, 39]); // 36 hat gaya
  assert.deepEqual(visibleLabels(1, 3), [0]);
  assert.deepEqual(visibleLabels(0, 1), []);
  for (const [n, e] of [[9, 2], [24, 3], [60, 7], [5, 5]] as const) {
    const v = visibleLabels(n, e);
    assert.equal(v[v.length - 1], n - 1);
    for (let i = 1; i < v.length; i++) assert.ok(v[i]! - v[i - 1]! >= Math.min(e, 1), `${n}/${e}`);
    if (v.length > 1) assert.ok(v[v.length - 1]! - v[v.length - 2]! >= e, `last gap ${n}/${e}: ${v}`);
  }
});
