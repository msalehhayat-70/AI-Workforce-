import { apiFetch } from "./client";
import { parseMemory, parseMemoryList, type MemoryItem, type MemoryKind, type MemoryList } from "../lib/memory";

export const listMemories = async (): Promise<MemoryList> => parseMemoryList(await apiFetch<unknown>("/memories"));

export async function addMemory(kind: MemoryKind, content: string): Promise<MemoryItem> {
  const m = parseMemory(await apiFetch<unknown>("/memories", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind, content }) }));
  if (!m) throw new Error("Unexpected response");
  return m;
}

export const deleteMemory = (id: string): Promise<void> => apiFetch<void>(`/memories/${encodeURIComponent(id)}`, { method: "DELETE" });
