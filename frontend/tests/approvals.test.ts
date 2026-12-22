import assert from "node:assert/strict";
import { test } from "node:test";

import {
  approvalErrorMessage, canDecide, canResend, checkDelivery, deliveryCreateError, deliveryLabel, deliveryLine, deliveryTone,
  needsPolling, parseApproval, parseApprovalList, parseOptions, type Approval,
} from "../src/lib/approvals";

const raw = (over: Record<string, unknown> = {}) => ({
  id: "a1", task_id: "t1", task_title: "Solar", channel: "email", to: "me@x.co", subject: "S", body: "B", sample: false,
  status: "pending", delivery_status: "none", delivery_error: null, created_at: "2026-12-17T10:00:00Z", decided_at: null, ...over,
});
const ap = (over: Record<string, unknown> = {}): Approval => parseApproval(raw(over))!;

test("parseApproval maps a good row", () => {
  const a = ap();
  assert.equal(a.taskId, "t1"); assert.equal(a.to, "me@x.co"); assert.equal(a.sample, false); assert.equal(a.deliveryStatus, "none");
});

test("parseApproval rejects malformed rows instead of guessing", () => {
  for (const bad of [null, "x", [], {}, raw({ id: 5 }), raw({ channel: "sms" }), raw({ status: "done" }), raw({ delivery_status: "ok" }), raw({ body: null }), raw({ created_at: undefined })]) {
    assert.equal(parseApproval(bad), null);
  }
});

test("parseApproval tolerates optional junk", () => {
  const a = ap({ to: 5, task_title: null, delivery_error: 3, decided_at: 1, sample: "yes" });
  assert.equal(a.to, null); assert.equal(a.taskTitle, "Task"); assert.equal(a.deliveryError, null); assert.equal(a.decidedAt, null); assert.equal(a.sample, false);
});

test("parseApprovalList drops bad items and survives bad shapes", () => {
  assert.equal(parseApprovalList({ items: [raw(), { nope: 1 }, raw({ id: "a2" })] }).length, 2);
  assert.deepEqual(parseApprovalList(null), []); assert.deepEqual(parseApprovalList({ items: "x" }), []);
});

test("parseOptions defaults to everything off", () => {
  assert.deepEqual(parseOptions(null), { email: false, webhook: false, emailDefault: null });
  assert.deepEqual(parseOptions({ email: true, webhook: "yes", email_default: "a@b.co" }), { email: true, webhook: false, emailDefault: "a@b.co" });
});

test("only a pending approval can be decided; only a failed approved one resent", () => {
  assert.equal(canDecide(ap()), true);
  assert.equal(canDecide(ap({ status: "approved", delivery_status: "queued" })), false);
  assert.equal(canDecide(ap({ status: "rejected" })), false);
  assert.equal(canResend(ap({ status: "approved", delivery_status: "failed" })), true);
  assert.equal(canResend(ap({ status: "approved", delivery_status: "sent" })), false);
  assert.equal(canResend(ap({ status: "rejected" })), false);
  assert.equal(canResend(ap()), false);
});

test("the wording never claims something was sent before approval", () => {
  assert.match(deliveryLine(ap()), /Nothing has been sent/);
  assert.match(deliveryLine(ap()), /only go to me@x\.co if you approve/);
  assert.match(deliveryLine(ap({ channel: "webhook", to: null })), /your webhook if you approve/);
  assert.match(deliveryLine(ap({ status: "rejected" })), /Nothing was sent/);
  assert.equal(deliveryLabel(ap()), "Needs your approval");
  assert.equal(deliveryLabel(ap({ status: "rejected" })), "Not sent");
});

test("delivery states read correctly and carry the right tone", () => {
  const s = (d: string, e: unknown = null) => ap({ status: "approved", delivery_status: d, delivery_error: e });
  assert.match(deliveryLine(s("queued")), /Waiting to be sent/); assert.match(deliveryLine(s("sending")), /Sending/);
  assert.match(deliveryLine(s("sent")), /^Sent to me@x\.co/); assert.equal(deliveryLine(s("failed", "Server down.")), "Server down.");
  assert.equal(deliveryLine(s("failed")), "Sending failed.");
  assert.equal(deliveryTone(s("sent")), "good"); assert.equal(deliveryTone(s("failed")), "bad"); assert.equal(deliveryTone(s("queued")), "pending");
  assert.equal(deliveryTone(ap()), "pending"); assert.equal(deliveryTone(ap({ status: "rejected" })), "muted");
  assert.deepEqual(["queued", "sending", "sent", "failed"].map((d) => deliveryLabel(s(d))), ["Queued", "Sending", "Sent", "Failed"]);
});

test("polling continues only while something is in flight", () => {
  const s = (d: string, st = "approved") => ap({ status: st, delivery_status: d });
  assert.equal(needsPolling([s("queued"), s("sent")]), true); assert.equal(needsPolling([s("sending")]), true);
  assert.equal(needsPolling([s("sent"), s("failed"), s("none", "pending"), s("none", "rejected")]), false); assert.equal(needsPolling([]), false);
});

test("error messages are safe and specific", () => {
  assert.match(approvalErrorMessage(409, "APPROVAL_ALREADY_DECIDED"), /already decided/);
  assert.match(approvalErrorMessage(404, "APPROVAL_NOT_FOUND"), /no longer exists/);
  assert.match(approvalErrorMessage(0, "NETWORK_ERROR"), /Cannot reach/);
  assert.match(approvalErrorMessage(500, "X"), /Try again/);
  assert.match(deliveryCreateError("DELIVERY_NOT_CONFIGURED")!, /not set up/); assert.equal(deliveryCreateError("OTHER"), null);
});

test("checkDelivery: none, webhook, and a strict email check", () => {
  assert.deepEqual(checkDelivery({ kind: "none" }), { ok: true, body: null });
  assert.deepEqual(checkDelivery({ kind: "webhook" }), { ok: true, body: { channel: "webhook" } });
  assert.deepEqual(checkDelivery({ kind: "email", to: "  me@x.co " }), { ok: true, body: { channel: "email", to: "me@x.co" } });
  for (const bad of ["", "a", "a@b", "a b@c.co", "a@b..co", "a..b@c.co", "a@b.co\nBcc: x@y.co", "x".repeat(250) + "@b.co"]) {
    assert.equal(checkDelivery({ kind: "email", to: bad }).ok, false, bad);
  }
});
