import type { TaskEvent, TaskStep } from "../api/tasks";

export interface TimelineRow {
  stepId: string;
  key: string;
  agent: string;
  status: string;
  /** 0..100, poore waqt ke hisaab se */
  left: number;
  width: number;
  /** Chal raha hai: bar abhi tak barh raha hai */
  open: boolean;
  /** Seconds mein dauraniya (chal raha ho to ab tak) */
  seconds: number | null;
  /** Skipped step jis ka koi start nahi: sirf ek nishan */
  marker: boolean;
}

export interface Timeline {
  rows: TimelineRow[];
  spanSeconds: number;
  /** Do ya zyada steps ka waqt overlap hua (parallel chalay) */
  parallel: boolean;
}

const MIN_WIDTH = 1.5; // percent: bohat chhota step bhi nazar aaye

/**
 * Events se har step ka [start, end] nikal kar Gantt rows. `now` sirf chalte hue steps ke liye (bar ab tak barhta hai).
 * Step ka event jis mein step_id na ho ya anjaan step ho, chhor diya jata hai.
 */
export function buildTimeline(events: TaskEvent[], steps: TaskStep[], now: number): Timeline {
  const known = new Map(steps.map((s) => [s.id, s] as const));
  const start = new Map<string, number>();
  const end = new Map<string, number>();
  const skipped = new Map<string, number>();
  for (const e of events) {
    if (!e.step_id || !known.has(e.step_id)) continue;
    const t = Date.parse(e.created_at);
    if (Number.isNaN(t)) continue;
    if (e.type === "step_started" && !start.has(e.step_id)) start.set(e.step_id, t);
    else if (e.type === "step_completed" || e.type === "step_failed") end.set(e.step_id, t);
    else if (e.type === "step_skipped") skipped.set(e.step_id, t);
  }
  const times = [...start.values(), ...end.values(), ...skipped.values()];
  if (times.length === 0) return { rows: [], spanSeconds: 0, parallel: false };

  const anyOpen = steps.some((s) => start.has(s.id) && !end.has(s.id) && s.status === "running");
  const t0 = Math.min(...times);
  const t1 = Math.max(...times, anyOpen ? now : 0);
  const span = Math.max(t1 - t0, 1);

  const rows: TimelineRow[] = [];
  const intervals: [number, number][] = [];
  for (const s of steps) {
    const st = start.get(s.id);
    const sk = skipped.get(s.id);
    if (st === undefined) {
      if (sk !== undefined) rows.push({ stepId: s.id, key: s.step_key, agent: s.agent, status: s.status, left: ((sk - t0) / span) * 100, width: 0, open: false, seconds: null, marker: true });
      continue;
    }
    const en = end.get(s.id);
    const open = en === undefined && s.status === "running";
    const stop = en ?? (open ? now : st);
    intervals.push([st, stop]);
    rows.push({
      stepId: s.id, key: s.step_key, agent: s.agent, status: s.status,
      left: ((st - t0) / span) * 100,
      width: Math.max(((Math.max(stop, st) - st) / span) * 100, MIN_WIDTH),
      open, seconds: Math.max(0, (stop - st) / 1000), marker: false,
    });
  }
  const sorted = [...intervals].sort((a, b) => a[0] - b[0]);
  let maxEnd = -Infinity;
  let parallel = false;
  for (const [s, e] of sorted) {
    if (s < maxEnd) parallel = true; // pichhle (kisi bhi) step ke khatam hone se pehle shuru
    maxEnd = Math.max(maxEnd, e);
  }
  return { rows, spanSeconds: span / 1000, parallel };
}

export const formatSeconds = (s: number): string => (s < 1 ? "<1s" : s < 60 ? `${Math.round(s)}s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`);
