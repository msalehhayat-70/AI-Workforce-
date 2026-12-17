import { useEffect, useState } from "react";

import type { TaskEvent, TaskStatus, TaskStep } from "../api/tasks";
import { edgeState, layoutGraph, NODE_H, NODE_W, runningCount } from "../lib/graph";
import type { LiveState } from "../lib/live";
import { agentColorVar, agentLabel, orderSteps, stepStatusLabel } from "../lib/plan";
import { buildTimeline, formatSeconds } from "../lib/timeline";

export const LIVE_LABEL: Record<LiveState, string> = {
  connecting: "Connecting…",
  live: "Live",
  reconnecting: "Reconnecting…",
  polling: "Updating every few seconds",
};

/** Har second ghari tick: chalte hue step ki bar barhti rehti hai. Kuch chal nahi raha to timer band. */
function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    setNow(Date.now());
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [active]);
  return now;
}

export function LiveBadge({ state, finished }: { state: LiveState | null; finished: boolean }) {
  if (finished || state === null) return null;
  return (
    <span className={`live-badge live-${state}`} role="status">
      <span className="live-dot" aria-hidden="true" />
      {LIVE_LABEL[state]}
    </span>
  );
}

interface Props {
  steps: TaskStep[];
  plan: Record<string, unknown> | null;
  events: TaskEvent[];
  taskStatus: TaskStatus;
  live: LiveState | null;
  finished: boolean;
  simulated: (s: TaskStep) => boolean;
}

/** Agent graph (kaun kis ke baad, kaun abhi chal raha hai) aur timeline (kaun kab chala, kaun saath chala). */
export function LivePanel({ steps, plan, events, taskStatus, live, finished, simulated }: Props) {
  const ordered = orderSteps(steps, plan);
  const running = runningCount(ordered);
  const now = useNow(running > 0);
  if (ordered.length === 0) return null;

  const layout = layoutGraph(ordered);
  const status = new Map(ordered.map((s) => [s.id, s.status] as const));
  const timeline = buildTimeline(events, ordered, now);
  const byId = new Map(ordered.map((s) => [s.id, s] as const));
  const label = (s: TaskStep) => stepStatusLabel(s.status, taskStatus, s.status === "completed" && simulated(s));

  return (
    <>
      <section className="panel" aria-labelledby="graph-title">
        <div className="panel-head">
          <h2 className="panel-title" id="graph-title">Agent graph</h2>
          <LiveBadge state={live} finished={finished} />
        </div>
        <p className="muted graph-caption">
          {running >= 2 ? `${running} agents are working at the same time.` : running === 1 ? "One agent is working." : finished ? "The run is over." : "Waiting for the next agent to start."}
        </p>
        <div className="graph-scroll">
          <svg className="graph" width={layout.width} height={layout.height} viewBox={`0 0 ${layout.width} ${layout.height}`} role="img" aria-label={`Plan graph with ${ordered.length} steps: ${ordered.map((s) => `${s.step_key} ${label(s)}`).join(", ")}`}>
            {layout.edges.map((e) => {
              const mx = (e.x1 + e.x2) / 2;
              return <path key={`${e.from}-${e.to}`} className={`graph-edge edge-${edgeState(e.from, e.to, status)}`} d={`M${e.x1},${e.y1} C${mx},${e.y1} ${mx},${e.y2} ${e.x2},${e.y2}`} fill="none" />;
            })}
            {layout.nodes.map((n) => {
              const s = byId.get(n.id)!;
              return (
                <g key={n.id} className={`graph-node node-${n.status}`} transform={`translate(${n.x},${n.y})`} style={{ ["--agent" as string]: agentColorVar(n.agent) }} data-step={n.key} data-status={n.status}>
                  <title>{`${agentLabel(n.agent)} (${n.key}): ${label(s)}`}</title>
                  <rect className="node-box" width={NODE_W} height={NODE_H} rx={10} />
                  <rect className="node-bar" width={5} height={NODE_H} rx={2} />
                  <text className="node-agent" x={16} y={22}>{agentLabel(n.agent)}</text>
                  <text className="node-status" x={16} y={40}>{n.key} · {label(s)}</text>
                </g>
              );
            })}
          </svg>
        </div>
      </section>

      <section className="panel" aria-labelledby="timeline-title">
        <h2 className="panel-title" id="timeline-title">Timeline</h2>
        {timeline.rows.length === 0 ? (
          <p className="muted">{finished ? "No step timing was recorded." : "Bars appear as soon as the first step starts."}</p>
        ) : (
          <>
            <p className="muted graph-caption">
              {formatSeconds(timeline.spanSeconds)} in total{timeline.parallel ? ". Bars that overlap ran in parallel." : "."}
            </p>
            <ul className="timeline">
              {timeline.rows.map((r) => (
                <li key={r.stepId} className="tl-row" style={{ ["--agent" as string]: agentColorVar(r.agent) }}>
                  <span className="tl-label">
                    <span className="agent-tag">{agentLabel(r.agent)}</span> <span className="plan-step-key">{r.key}</span>
                  </span>
                  <span className="tl-track">
                    {r.marker ? (
                      <span className="tl-marker" style={{ left: `${r.left}%` }} title="Skipped" />
                    ) : (
                      <span className={`tl-bar tl-${r.status}${r.open ? " tl-open" : ""}`} style={{ left: `${r.left}%`, width: `${Math.min(r.width, 100 - r.left)}%` }} />
                    )}
                  </span>
                  <span className="tl-time">{r.marker ? "Skipped" : r.seconds === null ? "" : formatSeconds(r.seconds)}</span>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </>
  );
}
