import type { TaskStatus } from "../api/tasks";

export const STATUS_LABEL: Record<TaskStatus, string> = {
  queued: "Queued",
  planning: "Planning",
  waiting_input: "Needs your input",
  running: "Running",
  waiting_approval: "Awaiting approval",
  needs_review: "Needs review",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

export const STATUS_ORDER = Object.keys(STATUS_LABEL) as TaskStatus[];
export const TERMINAL: readonly TaskStatus[] = ["completed", "failed", "cancelled"];

const fmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
export const formatDate = (iso: string): string => fmt.format(new Date(iso));
export const formatUsd = (n: number): string => `$${n.toFixed(2)}`;
