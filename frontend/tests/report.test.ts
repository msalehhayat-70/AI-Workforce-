import assert from "node:assert/strict";
import { test } from "node:test";

import { canDownloadReport, reportErrorMessage, reportFilename } from "../src/lib/report";

test("a report is offered only once the task has finished", () => {
  for (const s of ["completed", "needs_review", "waiting_approval"]) assert.equal(canDownloadReport(s), true, s);
  for (const s of ["queued", "planning", "running", "failed", "cancelled", ""]) assert.equal(canDownloadReport(s), false, s);
});

test("filename comes from the header only when it is plain and safe", () => {
  assert.equal(reportFilename('attachment; filename="solar-report-20261217.pdf"', "x.pdf"), "solar-report-20261217.pdf");
  assert.equal(reportFilename("attachment; filename=report.docx", "x.docx"), "report.docx");
  for (const bad of ['attachment; filename="../../etc/passwd"', 'attachment; filename="a/b.pdf"', 'attachment; filename="a b.pdf"', 'attachment; filename="<img>.pdf"', 'attachment; filename="..pdf"', "attachment", "", null, 'attachment; filename=""']) {
    assert.equal(reportFilename(bad as string | null, "fallback.pdf"), "fallback.pdf", String(bad));
  }
});

test("error messages are plain and specific", () => {
  assert.match(reportErrorMessage(409, "REPORT_NOT_READY"), /once the task has finished/);
  assert.match(reportErrorMessage(404, "X"), /no longer exists/);
  assert.match(reportErrorMessage(0, "NETWORK_ERROR"), /Cannot reach/);
  assert.match(reportErrorMessage(500, "X"), /Try again/);
});
