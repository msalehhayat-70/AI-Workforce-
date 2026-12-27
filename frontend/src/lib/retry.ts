import { RATE_LIMITED_MESSAGE } from "./errors";
/** "Retry from the failed step": kab dikhana hai, budget ka field kaise check hota hai. Server hi aakhri faisla karta hai. */
export const MAX_BUDGET = 20;

export function canRetry(status: string): boolean {
  return status === "failed";
}

/** Task budget khatam hone se fail hua? (server ka safe message "...reached its budget limit...") */
export function failedOnBudget(result: Record<string, unknown> | null | undefined): boolean {
  const msg = result?.["error"];
  return typeof msg === "string" && /budget/i.test(msg);
}

/** Budget khatam hua to double (upar se MAX_BUDGET tak), warna wahi budget. Dollar mein, 2 decimal. */
export function suggestedBudget(current: number, onBudget: boolean): number {
  const base = Number.isFinite(current) && current > 0 ? current : 0.5;
  const next = onBudget ? Math.min(MAX_BUDGET, base * 2) : Math.min(MAX_BUDGET, base);
  return Math.round(next * 100) / 100;
}

export type BudgetCheck = { ok: true; value: number | null } | { ok: false; message: string };

/** Khali = budget na badlo. Warna number, 0 se bara, MAX_BUDGET tak, 4 decimal tak, aur maujooda budget se kam nahi. */
export function checkBudgetInput(text: string, current: number): BudgetCheck {
  const t = text.trim().replace(/^\$/, "");
  if (t === "") return { ok: true, value: null };
  if (!/^\d+(\.\d{1,4})?$/.test(t)) return { ok: false, message: "Enter an amount like 1.00." };
  const n = Number(t);
  if (n <= 0) return { ok: false, message: "The budget must be more than $0." };
  if (n > MAX_BUDGET) return { ok: false, message: `The budget can be at most $${MAX_BUDGET}.` };
  if (n < current) return { ok: false, message: "A retry can only keep or raise the budget, not lower it." };
  return { ok: true, value: n === current ? null : n };
}

export function retryErrorMessage(status: number, code: string): string {
  if (code === "RATE_LIMITED") return RATE_LIMITED_MESSAGE;
  if (code === "TASK_NOT_RETRYABLE") return "This task is not failed any more, so it cannot be retried.";
  if (code === "TOO_MANY_ACTIVE_TASKS" || status === 429) return "You have too many active tasks. Finish or cancel one, then retry.";
  if (status === 422) return "That budget is not allowed. Check the amount and try again.";
  return "Could not retry the task. Try again.";
}

export interface StepCounts {
  done: number;
  total: number;
}

/** Failed task par: kitne steps pehle se complete hain (retry mein bache rahenge). */
export function keptSteps(steps: { status: string }[]): StepCounts {
  return { done: steps.filter((s) => s.status === "completed").length, total: steps.length };
}

export function keptLine(c: StepCounts): string {
  if (c.total === 0) return "The plan will be made again from the start.";
  if (c.done === 0) return "No step had finished, so every step will run.";
  const left = c.total - c.done;
  return `${c.done} of ${c.total} step${c.total === 1 ? "" : "s"} already finished and will be kept. ${left} will run.`;
}
