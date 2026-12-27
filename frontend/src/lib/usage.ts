/** Usage summary: server ka data `unknown` maan kar jancha jata hai; chart ke liye shakal yahan banti hai. */
import type { ChartSpec } from "./analysis";
import { RATE_LIMITED_MESSAGE } from "./errors";


export interface DayUsage { date: string; cost: number; calls: number }
export interface ModelUsage { provider: string; model: string; cost: number; calls: number; inputTokens: number; outputTokens: number; share: number }
export interface AgentUsage { agent: string; cost: number; calls: number; share: number }
export interface Usage {
  days: number; from: string; to: string;
  totals: { cost: number; calls: number; tasks: number; inputTokens: number; outputTokens: number };
  byDay: DayUsage[]; byModel: ModelUsage[]; byAgent: AgentUsage[];
  taskTotal: number; byStatus: Record<string, number>;
}

export const RANGES = [7, 30, 90] as const;
export type Range = (typeof RANGES)[number];

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const num = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? v : 0);
const str = (v: unknown, d = ""): string => (typeof v === "string" ? v : d);
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export function parseUsage(raw: unknown): Usage | null {
  if (!isObj(raw) || !isObj(raw["totals"]) || !Array.isArray(raw["by_day"])) return null;
  const t = raw["totals"];
  const byDay: DayUsage[] = [];
  for (const d of raw["by_day"].slice(0, 90)) {
    if (isObj(d) && typeof d["date"] === "string" && DATE.test(d["date"])) byDay.push({ date: d["date"], cost: num(d["cost_usd"]), calls: num(d["calls"]) });
  }
  if (byDay.length === 0) return null;
  const byModel: ModelUsage[] = list(raw["by_model"]).slice(0, 20).flatMap((m) =>
    isObj(m) && typeof m["model"] === "string"
      ? [{ provider: str(m["provider"], "unknown"), model: m["model"], cost: num(m["cost_usd"]), calls: num(m["calls"]), inputTokens: num(m["input_tokens"]), outputTokens: num(m["output_tokens"]), share: Math.min(100, num(m["share"])) }]
      : [],
  );
  const byAgent: AgentUsage[] = list(raw["by_agent"]).slice(0, 20).flatMap((a) =>
    isObj(a) && typeof a["agent"] === "string" ? [{ agent: a["agent"], cost: num(a["cost_usd"]), calls: num(a["calls"]), share: Math.min(100, num(a["share"])) }] : [],
  );
  const tasks = isObj(raw["tasks"]) ? raw["tasks"] : {};
  const byStatus: Record<string, number> = {};
  if (isObj(tasks["by_status"])) for (const [k, v] of Object.entries(tasks["by_status"])) byStatus[k] = num(v);
  return {
    days: num(raw["days"]), from: str(raw["from"]), to: str(raw["to"]),
    totals: { cost: num(t["cost_usd"]), calls: num(t["calls"]), tasks: num(t["tasks_with_usage"]), inputTokens: num(t["input_tokens"]), outputTokens: num(t["output_tokens"]) },
    byDay, byModel, byAgent, taskTotal: num(tasks["total"]), byStatus,
  };
}

const AGENT_NAME: Record<string, string> = { manager: "Manager", research: "Research", data_analyst: "Data Analyst", content: "Content Writer", seo: "SEO", developer: "Developer", qa: "QA", other: "Other" };
export const agentLabel = (id: string): string => AGENT_NAME[id] ?? id;

const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** "2026-12-05" -> "Dec 5" (time zone se bachne ke liye string se, Date se nahi) */
export function shortDate(iso: string): string {
  const m = DATE.exec(iso) ? iso.split("-") : null;
  return m ? `${MONTH[Number(m[1]) - 1] ?? m[1]} ${Number(m[2])}` : iso;
}

export const formatTokens = (n: number): string => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)}M` : n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(Math.round(n)));
export const rangeLabel = (d: number): string => `Last ${d} days`;

export function hasUsage(u: Usage): boolean {
  return u.totals.calls > 0;
}

/** Roz ka kharcha: ek series, line chart. Cost 6 decimals tak rakhi jati hai (chhote kharche 0 na dikhen). */
export function dailySpec(u: Usage): ChartSpec {
  return { id: "daily-cost", kind: "line", title: "Daily spend", xLabel: "Day", yLabel: "USD", data: u.byDay.map((d) => ({ label: shortDate(d.date), value: d.cost })) };
}

export function averagePerTask(u: Usage): number | null {
  return u.totals.tasks > 0 ? u.totals.cost / u.totals.tasks : null;
}

export function usageErrorMessage(e: unknown): string {
  const code = typeof e === "object" && e !== null && "code" in e ? String((e as { code: unknown }).code) : "";
  if (code === "RATE_LIMITED") return RATE_LIMITED_MESSAGE;
  return code === "NETWORK_ERROR" ? "Cannot reach the server. Check your connection and try again." : "Could not load usage. Try again.";
}
