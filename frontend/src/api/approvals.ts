import { apiFetch } from "./client";
import { parseApproval, parseApprovalList, parseOptions, type Approval, type DeliveryOptions } from "../lib/approvals";

export type Filter = "pending" | "decided" | "all";

export const getDeliveryOptions = async (): Promise<DeliveryOptions> => parseOptions(await apiFetch<unknown>("/delivery/options"));

export const listApprovals = async (status: Filter = "pending"): Promise<Approval[]> =>
  parseApprovalList(await apiFetch<unknown>(`/approvals?status=${status}`));

async function act(id: string, verb: "approve" | "reject" | "resend"): Promise<Approval> {
  const a = parseApproval(await apiFetch<unknown>(`/approvals/${encodeURIComponent(id)}/${verb}`, { method: "POST" }));
  if (!a) throw new Error("Unexpected response");
  return a;
}
export const approve = (id: string) => act(id, "approve");
export const reject = (id: string) => act(id, "reject");
export const resend = (id: string) => act(id, "resend");
