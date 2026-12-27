import { isRateLimited, RATE_LIMITED_MESSAGE } from "./errors";
/** Approvals: server se aaya data `unknown` maan kar jancha jata hai. Yahan sirf parsing aur chhote faislay; UI alag. */
export type Channel = "email" | "webhook";
export type ApprovalStatus = "pending" | "approved" | "rejected";
export type DeliveryStatus = "none" | "queued" | "sending" | "sent" | "failed";

export interface Approval {
  id: string;
  taskId: string;
  taskTitle: string;
  channel: Channel;
  to: string | null;
  subject: string;
  body: string;
  sample: boolean;
  status: ApprovalStatus;
  deliveryStatus: DeliveryStatus;
  deliveryError: string | null;
  createdAt: string;
  decidedAt: string | null;
}

export interface DeliveryOptions {
  email: boolean;
  webhook: boolean;
  emailDefault: string | null;
}

const STATUSES: ApprovalStatus[] = ["pending", "approved", "rejected"];
const DELIVERY: DeliveryStatus[] = ["none", "queued", "sending", "sent", "failed"];
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const str = (v: unknown): v is string => typeof v === "string";

export function parseApproval(raw: unknown): Approval | null {
  if (!isObj(raw)) return null;
  const { id, task_id, task_title, channel, to, subject, body, sample, status, delivery_status, delivery_error, created_at, decided_at } = raw;
  if (!str(id) || !str(task_id) || !str(subject) || !str(body) || !str(created_at)) return null;
  if (channel !== "email" && channel !== "webhook") return null;
  if (!STATUSES.includes(status as ApprovalStatus) || !DELIVERY.includes(delivery_status as DeliveryStatus)) return null;
  return {
    id, taskId: task_id, taskTitle: str(task_title) ? task_title : "Task", channel,
    to: str(to) ? to : null, subject, body, sample: sample === true,
    status: status as ApprovalStatus, deliveryStatus: delivery_status as DeliveryStatus,
    deliveryError: str(delivery_error) ? delivery_error : null, createdAt: created_at, decidedAt: str(decided_at) ? decided_at : null,
  };
}

export function parseApprovalList(raw: unknown): Approval[] {
  if (!isObj(raw) || !Array.isArray(raw["items"])) return [];
  return raw["items"].map(parseApproval).filter((a): a is Approval => a !== null);
}

export function parseOptions(raw: unknown): DeliveryOptions {
  if (!isObj(raw)) return { email: false, webhook: false, emailDefault: null };
  return { email: raw["email"] === true, webhook: raw["webhook"] === true, emailDefault: str(raw["email_default"]) ? raw["email_default"] : null };
}

export const canDecide = (a: Approval): boolean => a.status === "pending";
export const canResend = (a: Approval): boolean => a.status === "approved" && a.deliveryStatus === "failed";

/** Insaan ke liye ek line: kya hua / kya hoga. */
export function deliveryLine(a: Approval): string {
  const where = a.channel === "email" ? (a.to ?? "the recipient") : "your webhook";
  if (a.status === "pending") return `Nothing has been sent. It will only go to ${where} if you approve.`;
  if (a.status === "rejected") return "You chose not to send this. Nothing was sent.";
  switch (a.deliveryStatus) {
    case "queued": return `Approved. Waiting to be sent to ${where}.`;
    case "sending": return `Sending to ${where}…`;
    case "sent": return `Sent to ${where}.`;
    case "failed": return a.deliveryError ?? "Sending failed.";
    default: return "Approved.";
  }
}

export type Tone = "pending" | "good" | "bad" | "muted";
export function deliveryTone(a: Approval): Tone {
  if (a.status === "pending") return "pending";
  if (a.status === "rejected") return "muted";
  return a.deliveryStatus === "sent" ? "good" : a.deliveryStatus === "failed" ? "bad" : "pending";
}
export function deliveryLabel(a: Approval): string {
  if (a.status === "pending") return "Needs your approval";
  if (a.status === "rejected") return "Not sent";
  return { none: "Approved", queued: "Queued", sending: "Sending", sent: "Sent", failed: "Failed" }[a.deliveryStatus];
}

/** Abhi bhi hil rahi (queued/sending) approvals ho to list dobara poll karni chahiye. */
export const needsPolling = (items: Approval[]): boolean => items.some((a) => a.status === "approved" && (a.deliveryStatus === "queued" || a.deliveryStatus === "sending"));

export function approvalErrorMessage(status: number, code: string): string {
  if (isRateLimited(status, code)) return RATE_LIMITED_MESSAGE;
  if (code === "APPROVAL_ALREADY_DECIDED" || status === 409) return "This was already decided. The list has been refreshed.";
  if (code === "APPROVAL_NOT_FOUND" || status === 404) return "This approval no longer exists.";
  if (code === "NETWORK_ERROR") return "Cannot reach the server. Check that the backend is running, then try again.";
  return "Could not complete that. Try again.";
}

export type DeliveryChoice = { kind: "none" } | { kind: "email"; to: string } | { kind: "webhook" };
export const EMAIL_RE = /^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;

export function checkDelivery(choice: DeliveryChoice): { ok: true; body: { channel: Channel; to?: string } | null } | { ok: false; message: string } {
  if (choice.kind === "none") return { ok: true, body: null };
  if (choice.kind === "webhook") return { ok: true, body: { channel: "webhook" } };
  const to = choice.to.trim();
  if (!to || to.length > 254 || to.includes("..") || !EMAIL_RE.test(to)) return { ok: false, message: "Enter a valid email address." };
  return { ok: true, body: { channel: "email", to } };
}

export function deliveryCreateError(code: string): string | null {
  return code === "DELIVERY_NOT_CONFIGURED" ? "That delivery option is not set up on this server. Choose another or none." : null;
}
