import { apiStream } from "./client";
import type { OpenStream } from "../lib/live";

/** `GET /tasks/{id}/stream` (SSE) ko fetch se kholta hai; `Last-Event-ID` se wahin se jari. */
export const openTaskStream = (taskId: string): OpenStream => async (lastEventId, signal) => {
  const headers: Record<string, string> = { Accept: "text/event-stream" };
  if (lastEventId > 0) headers["Last-Event-ID"] = String(lastEventId);
  const res = await apiStream(`/tasks/${encodeURIComponent(taskId)}/stream`, { headers, signal });
  if (res.body === null) throw new Error("stream has no body");
  return res.body;
};
