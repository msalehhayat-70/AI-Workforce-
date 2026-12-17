import type { TaskStep } from "../api/tasks";

export interface GraphNode {
  id: string;
  key: string;
  agent: string;
  status: string;
  level: number;
  x: number;
  y: number;
}
export interface GraphEdge {
  from: string; // step id
  to: string;
  x1: number; y1: number; x2: number; y2: number;
}
export interface GraphLayout {
  nodes: GraphNode[];
  edges: GraphEdge[];
  width: number;
  height: number;
}

export const NODE_W = 132;
export const NODE_H = 54;
const GAP_X = 56;
const GAP_Y = 18;
const PAD = 12;

const keysOf = (s: TaskStep): string[] => s.depends_on.filter((d): d is string => typeof d === "string");

/**
 * Plan ka DAG layout. Level = sab se lambe raaste ki gehrai (jis step ki koi dependency nahi wo level 0), is liye ek hi level
 * ke steps ek saath (parallel) chal sakte hain aur ek hi column mein dikhte hain. Anjaan dependency chhor di jati hai;
 * cycle ho (Manager ka validator ise rokta hai, phir bhi) to crash nahi hota: cycle ke steps level 0 par.
 */
export function layoutGraph(steps: TaskStep[]): GraphLayout {
  const byKey = new Map(steps.map((s) => [s.step_key, s] as const));
  const level = new Map<string, number>();
  const visiting = new Set<string>();

  const depth = (key: string): number => {
    const known = level.get(key);
    if (known !== undefined) return known;
    if (visiting.has(key)) return 0; // cycle
    visiting.add(key);
    const step = byKey.get(key)!;
    let d = 0;
    for (const dep of keysOf(step)) if (byKey.has(dep) && dep !== key) d = Math.max(d, depth(dep) + 1);
    visiting.delete(key);
    level.set(key, d);
    return d;
  };
  for (const s of steps) depth(s.step_key);

  const columns = new Map<number, TaskStep[]>();
  for (const s of steps) {
    const l = level.get(s.step_key) ?? 0;
    columns.set(l, [...(columns.get(l) ?? []), s]);
  }
  const levels = [...columns.keys()].sort((a, b) => a - b);
  const tallest = Math.max(0, ...[...columns.values()].map((c) => c.length));
  const height = tallest === 0 ? 0 : PAD * 2 + tallest * NODE_H + (tallest - 1) * GAP_Y;

  const nodes: GraphNode[] = [];
  levels.forEach((l, col) => {
    const members = columns.get(l)!;
    const colH = members.length * NODE_H + (members.length - 1) * GAP_Y;
    const top = (height - colH) / 2; // column ko beech mein
    members.forEach((s, row) => {
      nodes.push({ id: s.id, key: s.step_key, agent: s.agent, status: s.status, level: l, x: PAD + col * (NODE_W + GAP_X), y: top + row * (NODE_H + GAP_Y) });
    });
  });
  const pos = new Map(nodes.map((n) => [n.key, n] as const));

  const edges: GraphEdge[] = [];
  for (const s of steps) {
    const to = pos.get(s.step_key)!;
    for (const dep of new Set(keysOf(s))) {
      const from = pos.get(dep);
      if (!from || dep === s.step_key) continue;
      edges.push({ from: from.id, to: to.id, x1: from.x + NODE_W, y1: from.y + NODE_H / 2, x2: to.x, y2: to.y + NODE_H / 2 });
    }
  }
  const width = nodes.length === 0 ? 0 : PAD * 2 + levels.length * NODE_W + (levels.length - 1) * GAP_X;
  return { nodes, edges, width, height };
}

/** Is waqt kitne steps ek saath chal rahe hain. */
export const runningCount = (steps: TaskStep[]): number => steps.filter((s) => s.status === "running").length;

/** Edge ka rang/halat: dependency poori (from done) ho to "done", chal rahi ho to "active", warna "idle". */
export function edgeState(from: string, to: string, status: Map<string, string>): "done" | "active" | "idle" {
  const f = status.get(from);
  const t = status.get(to);
  if (f === "completed" && (t === "running" || t === "completed")) return t === "running" ? "active" : "done";
  if (f === "completed") return "done";
  return "idle";
}
