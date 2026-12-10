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

/** AI ka kharcha: bohat chhoti raqam bhi nazar aaye ($0.0004), bari raqam 2 decimals mein. */
export const formatCost = (n: number): string => (n === 0 ? "$0.00" : n < 0.01 ? `$${n.toFixed(4)}` : `$${n.toFixed(2)}`);

/** Budget ka kitna hissa kharch hua, 0..1 (budget 0 ho to 1). */
export const budgetUsed = (cost: number, budget: number): number => (budget <= 0 ? 1 : Math.min(1, Math.max(0, cost / budget)));
