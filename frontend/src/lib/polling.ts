import type { TaskStatus } from "../api/tasks";
import { TERMINAL } from "./taskStatus";

export const POLL_MS = 3000;

/** Task abhi badal sakta hai to true. Live SSE Day 13 mein aayegi; tab tak detail page har POLL_MS par naya haal poochta hai. */
export const shouldPoll = (status: TaskStatus): boolean => !TERMINAL.includes(status);

/** Naye events purane events ke baad jorta hai (id se duplicate nahi banata). */
export function mergeEvents<T extends { id: number }>(old: T[], fresh: T[]): T[] {
  const seen = new Set(old.map((e) => e.id));
  return [...old, ...fresh.filter((e) => !seen.has(e.id))].sort((a, b) => a.id - b.id);
}
