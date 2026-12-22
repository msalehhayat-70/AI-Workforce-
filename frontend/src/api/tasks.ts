import { apiFetch } from "./client";

export type TaskStatus =
  | "queued" | "planning" | "waiting_input" | "running" | "waiting_approval"
  | "needs_review" | "completed" | "failed" | "cancelled"; // prettier-ignore

export interface Task {
  id: string;
  title: string;
  request: string;
  status: TaskStatus;
  budget_usd: number;
  created_at: string;
  completed_at: string | null;
}

export interface TaskStep {
  id: string;
  step_key: string;
  agent: string;
  instruction: string;
  status: string;
  depends_on: unknown[];
  output?: Record<string, unknown> | null;
  error?: string | null;
}

export interface TaskUsage {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
}

export interface TaskFile {
  id: string;
  filename: string;
  size_bytes: number;
}

export interface TaskDetail extends Task {
  file?: TaskFile | null;
  usage: TaskUsage;
  plan: Record<string, unknown> | null;
  result: Record<string, unknown> | null;
  steps: TaskStep[];
}

export interface TaskEvent {
  id: number;
  type: string;
  message: string;
  created_at: string;
  step_id?: string | null;
}

export interface TaskList {
  items: Task[];
  total: number;
  page: number;
  page_size: number;
}

export interface ListParams {
  status?: TaskStatus | "";
  q?: string;
  page?: number;
  pageSize?: number;
}

export const DEFAULT_PAGE_SIZE = 20;

/** Query string banata hai; default/khali values chhod deta hai (taake URL saaf rahe). */
export function buildListQuery({ status, q, page = 1, pageSize = DEFAULT_PAGE_SIZE }: ListParams): string {
  const p = new URLSearchParams();
  if (status) p.set("status", status);
  const term = q?.trim();
  if (term) p.set("q", term.slice(0, 100));
  if (page > 1) p.set("page", String(page));
  if (pageSize !== DEFAULT_PAGE_SIZE) p.set("page_size", String(pageSize));
  const s = p.toString();
  return s ? `?${s}` : "";
}

export const createTask = (request: string, budgetUsd: number, fileId?: string, delivery?: { channel: "email" | "webhook"; to?: string } | null): Promise<Task> =>
  apiFetch<Task>("/tasks", {
    method: "POST",
    body: JSON.stringify({ request, budget_usd: budgetUsd, ...(fileId ? { file_id: fileId } : {}), ...(delivery ? { delivery } : {}) }),
  });

export const listTasks = (params: ListParams): Promise<TaskList> =>
  apiFetch<TaskList>(`/tasks${buildListQuery(params)}`);

export const getTask = (id: string): Promise<TaskDetail> => apiFetch<TaskDetail>(`/tasks/${encodeURIComponent(id)}`);

export const getTaskEvents = (id: string, after = 0): Promise<{ items: TaskEvent[] }> =>
  apiFetch<{ items: TaskEvent[] }>(`/tasks/${encodeURIComponent(id)}/events${after > 0 ? `?after=${after}` : ""}`);

export const cancelTask = (id: string): Promise<TaskDetail> =>
  apiFetch<TaskDetail>(`/tasks/${encodeURIComponent(id)}/cancel`, { method: "POST" });

/** Failed task ko wahin se dobara chalana: complete steps bache rehte hain. `budgetUsd` sirf barha sakta hai. */
export const retryTask = (id: string, budgetUsd?: number | null): Promise<TaskDetail> =>
  apiFetch<TaskDetail>(`/tasks/${encodeURIComponent(id)}/retry`, {
    method: "POST",
    ...(budgetUsd != null ? { body: JSON.stringify({ budget_usd: budgetUsd }) } : {}),
  });
