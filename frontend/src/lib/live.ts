import type { TaskEvent } from "../api/tasks";
import { SseParser } from "./sse";

export type LiveState = "connecting" | "live" | "reconnecting" | "polling";

export const BACKOFF_MS = [1000, 2000, 4000, 8000, 15000] as const;
export const MAX_FAILURES = 6; // itni lagatar nakami ke baad polling par wapas

/** n-wi nakami ke baad kitni der ruken (aakhri value par tik jata hai). */
export const backoffDelay = (failures: number): number => BACKOFF_MS[Math.min(Math.max(failures, 1), BACKOFF_MS.length) - 1]!;

/** Server ka `task_event` JSON, jo hum maante hain: shape check ke baad. Ghalat ho to null. */
export function parseTaskEvent(data: string): TaskEvent | null {
  try {
    const v: unknown = JSON.parse(data);
    if (typeof v !== "object" || v === null) return null;
    const o = v as Record<string, unknown>;
    if (typeof o["id"] !== "number" || !Number.isInteger(o["id"]) || typeof o["type"] !== "string" || typeof o["message"] !== "string" || typeof o["created_at"] !== "string") return null;
    return { id: o["id"], type: o["type"], message: o["message"], created_at: o["created_at"], step_id: typeof o["step_id"] === "string" ? o["step_id"] : null };
  } catch {
    return null;
  }
}

export type OpenStream = (lastEventId: number, signal: AbortSignal) => Promise<ReadableStream<Uint8Array>>;

export interface LiveHandlers {
  onEvent: (e: TaskEvent) => void;
  /** Task ya steps ka status badla: naya haal server se mangwao. */
  onProgress: () => void;
  /** Stream ne bataya task khatam (ya hai hi nahi). */
  onEnd: (status: string) => void;
  onState: (s: LiveState) => void;
}

export interface LiveOptions {
  open: OpenStream;
  sleep?: (ms: number, signal: AbortSignal) => Promise<void>;
  maxFailures?: number;
}

const abortableSleep = (ms: number, signal: AbortSignal): Promise<void> =>
  new Promise((resolve) => {
    if (signal.aborted) return resolve();
    const t = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => { clearTimeout(t); resolve(); }, { once: true });
  });

/**
 * Live connection: kholo, parho, toote to backoff ke saath `Last-Event-ID` se wahin se dobara.
 * MAX_FAILURES lagatar nakami par "polling" state mein jakar ruk jata hai (UI tab 3s polling par chalta hai).
 * `stop()` se foran band; uske baad koi handler nahi chalta.
 */
export function startLive(handlers: LiveHandlers, opts: LiveOptions): { stop: () => void } {
  const ctl = new AbortController();
  const sleep = opts.sleep ?? abortableSleep;
  const maxFailures = opts.maxFailures ?? MAX_FAILURES;
  let lastId = 0;
  let stopped = false;
  const emit = <T,>(fn: (x: T) => void, x: T) => { if (!stopped) fn(x); };

  void (async () => {
    let failures = 0;
    emit(handlers.onState, "connecting");
    while (!stopped) {
      let ended = false;
      let gotData = false;
      let failed = false; // is koshish mein kuch ghalat hua (open fail, server error, ya kuch bheje baghair band)
      try {
        const stream = await opts.open(lastId, ctl.signal);
        const reader = stream.getReader();
        const decoder = new TextDecoder();
        const parser = new SseParser();
        for (;;) {
          const { done, value } = await reader.read();
          if (done || stopped) break;
          for (const m of parser.push(decoder.decode(value, { stream: true }))) {
            // Sehat ka saboot = koi asli message (error nahi). Sirf bytes aana kaafi nahi: server "retry:" bhej kar turant error de sakta hai.
            if (m.event !== "error" && !gotData) { gotData = true; failures = 0; emit(handlers.onState, "live"); }
            if (m.event === "task_event") {
              const e = parseTaskEvent(m.data);
              if (e) { lastId = Math.max(lastId, e.id); emit(handlers.onEvent, e); }
            } else if (m.event === "progress") emit(() => handlers.onProgress(), undefined);
            else if (m.event === "end") {
              let status = "unknown";
              try { status = String((JSON.parse(m.data) as { status?: unknown }).status ?? "unknown"); } catch { /* ghalat end: status unknown */ }
              ended = true;
              emit(handlers.onEnd, status);
            } else if (m.event === "error") failed = true; // server ne band kiya: neeche reconnect
          }
          if (ended) break;
        }
        reader.cancel().catch(() => undefined);
      } catch {
        if (stopped) return;
        failed = true;
      }
      if (ended || stopped) return;
      // "reconnect" ya normal band hona (gotData, koi error nahi) = nakami nahi; seedha dobara. Warna backoff.
      if (!gotData) failed = true;
      if (failed) failures += 1;
      if (failures >= maxFailures) { emit(handlers.onState, "polling"); return; }
      emit(handlers.onState, "reconnecting");
      await sleep(failed ? backoffDelay(failures) : 500, ctl.signal);
    }
  })();

  return { stop: () => { stopped = true; ctl.abort(); } };
}
