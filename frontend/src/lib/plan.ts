import type { TaskStatus, TaskStep } from "../api/tasks";

/** Manager ka plan, jaisa API `plan` mein deta hai (unknown se safe tarah nikala jata hai: server ki shape par aankh band kar bharosa nahi). */
export interface PlanView {
  goal: string;
  deliverable: string;
  successCriteria: string[];
  source: string;
  stepCount: number;
}

const isStr = (v: unknown): v is string => typeof v === "string" && v.trim() !== "";

export function parsePlan(raw: Record<string, unknown> | null): PlanView | null {
  if (!raw || !isStr(raw["goal"])) return null;
  const criteria = Array.isArray(raw["success_criteria"]) ? raw["success_criteria"].filter(isStr) : [];
  const steps = Array.isArray(raw["steps"]) ? raw["steps"].length : 0;
  return {
    goal: raw["goal"],
    deliverable: isStr(raw["deliverable"]) ? raw["deliverable"] : "",
    successCriteria: criteria,
    source: isStr(raw["source"]) ? raw["source"] : "",
    stepCount: steps,
  };
}

/** "rules" = offline keywords (koi AI model nahi), "llm:<model>" = model ne banaya. */
export function sourceLabel(source: string): string {
  if (source === "rules") return "Offline rules (no AI model used)";
  if (source.startsWith("llm:")) return `AI model ${source.slice(4)}`;
  return "Unknown";
}

export const AGENT_LABEL: Record<string, string> = {
  manager: "Manager",
  research: "Research",
  data_analyst: "Data analyst",
  content: "Content writer",
  seo: "SEO",
  developer: "Developer",
  qa: "QA",
};
export const agentLabel = (agent: string): string => AGENT_LABEL[agent] ?? agent;

/** CSS variable ka naam: `data_analyst` ka rang `--agent-data` hai, baqi agent ke naam par. */
export const agentColorVar = (agent: string): string =>
  `var(--agent-${agent === "data_analyst" ? "data" : agent in AGENT_LABEL ? agent : "manager"})`;

const STEP_LABEL: Record<string, string> = {
  pending: "Waiting",
  running: "Running",
  completed: "Done",
  failed: "Failed",
  skipped: "Skipped",
};

/**
 * Task khatam ho chuka ho aur step abhi bhi pending ho to wo chala hi nahi: "Waiting" jhoot hota.
 * `simulated`: task ka result "demo" hai, yani koi asli agent nahi chala: "Done" ki jagah "Simulated" (warna jhoota daawa).
 */
export function stepStatusLabel(status: string, taskStatus: TaskStatus, simulated = false): string {
  const finished = taskStatus === "completed" || taskStatus === "failed" || taskStatus === "cancelled";
  if (status === "pending" && finished) return "Not run";
  if (status === "completed" && simulated) return "Simulated";
  return STEP_LABEL[status] ?? status;
}

/** "after s1, s2" (khali ho to ""). */
export function dependsLabel(depends: unknown[]): string {
  const keys = depends.filter(isStr);
  return keys.length === 0 ? "" : `after ${keys.join(", ")}`;
}

/** Steps ko plan ke order mein rakhta hai (API ka order barabar hona chahiye, ye us par bharosa nahi karta). */
export function orderSteps(steps: TaskStep[], raw: Record<string, unknown> | null): TaskStep[] {
  const planned = raw && Array.isArray(raw["steps"]) ? raw["steps"] : [];
  const index = new Map<string, number>();
  planned.forEach((s, i) => {
    const id = (s as { id?: unknown } | null)?.id;
    if (typeof id === "string" && !index.has(id)) index.set(id, i);
  });
  const pos = (s: TaskStep): number => index.get(s.step_key) ?? Number.MAX_SAFE_INTEGER;
  return [...steps].sort((a, b) => pos(a) - pos(b)); // sort stable hai: anjaan steps apne API order mein aakhir mein
}
