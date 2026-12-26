import { apiFetch } from "./client";
import { parseUsage, type Usage } from "../lib/usage";

export async function getUsage(days: number): Promise<Usage> {
  const u = parseUsage(await apiFetch<unknown>(`/usage/summary?days=${encodeURIComponent(String(days))}`));
  if (!u) throw new Error("Unexpected response");
  return u;
}
