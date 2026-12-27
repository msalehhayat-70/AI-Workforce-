/** Memory notes: user apne notes likhta aur mitata hai. Agents abhi inhein nahi parhte (UI mein yahi likha hai). */
import { RATE_LIMITED_MESSAGE } from "./errors";

export type MemoryKind = "preference" | "note";
export interface MemoryItem { id: string; kind: MemoryKind; content: string; createdAt: string }
export interface MemoryList { items: MemoryItem[]; limit: number; maxContent: number }

export const DEFAULT_LIMIT = 50;
export const DEFAULT_MAX = 500;
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

export function parseMemory(raw: unknown): MemoryItem | null {
  if (!isObj(raw) || typeof raw["id"] !== "string" || typeof raw["content"] !== "string" || typeof raw["created_at"] !== "string") return null;
  const kind = raw["kind"] === "preference" ? "preference" : raw["kind"] === "note" ? "note" : null;
  return kind ? { id: raw["id"], kind, content: raw["content"], createdAt: raw["created_at"] } : null;
}

export function parseMemoryList(raw: unknown): MemoryList {
  const o = isObj(raw) ? raw : {};
  const items = (Array.isArray(o["items"]) ? o["items"] : []).flatMap((i) => parseMemory(i) ?? []);
  const lim = o["limit"], max = o["max_content"];
  return {
    items,
    limit: typeof lim === "number" && lim > 0 ? Math.floor(lim) : DEFAULT_LIMIT,
    maxContent: typeof max === "number" && max > 0 ? Math.floor(max) : DEFAULT_MAX,
  };
}

/** Bhejne se pehle ki jaanch; server wahi usool dobara lagata hai. null = theek hai. */
export function checkNote(text: string, max: number): string | null {
  const t = text.trim();
  if (!t) return "Write a note first.";
  if (t.length > max) return `Keep a note under ${max} characters.`;
  return null;
}

export const KIND_LABEL: Record<MemoryKind, string> = { preference: "Preference", note: "Note" };
export const atLimit = (count: number, limit: number): boolean => count >= limit;

export function memoryErrorMessage(e: unknown): string {
  const code = typeof e === "object" && e !== null && "code" in e ? String((e as { code: unknown }).code) : "";
  switch (code) {
    case "RATE_LIMITED": return RATE_LIMITED_MESSAGE;
    case "NETWORK_ERROR": return "Cannot reach the server. Check your connection and try again.";
    case "MEMORY_LIMIT": return "You have reached the note limit. Delete one first.";
    case "MEMORY_TOO_LONG": return "That note is too long.";
    case "MEMORY_INVALID": return "That note cannot be saved. Check the text.";
    case "MEMORY_NOT_FOUND": return "That note was already deleted.";
    default: return "Something went wrong. Try again.";
  }
}
