import { useCallback, useEffect, useState } from "react";

import { getUsage } from "../api/usage";
import { Chart } from "../components/Chart";
import { UsageTiles } from "../components/UsageTiles";
import { formatCost } from "../lib/taskStatus";
import { agentLabel, dailySpec, formatTokens, hasUsage, rangeLabel, RANGES, usageErrorMessage, type Usage } from "../lib/usage";

type View = { state: "loading" } | { state: "error"; message: string } | { state: "ok"; data: Usage };

function Share({ value }: { value: number }) {
  return (
    <span className="share" aria-hidden="true">
      <span className="share-fill" style={{ width: `${Math.max(2, value)}%` }} />
    </span>
  );
}

export function UsagePage() {
  const [days, setDays] = useState<number>(30);
  const [view, setView] = useState<View>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);

  const load = useCallback(() => {
    let live = true;
    setView({ state: "loading" });
    getUsage(days).then(
      (data) => live && setView({ state: "ok", data }),
      (e: unknown) => live && setView({ state: "error", message: usageErrorMessage(e) }),
    );
    return () => {
      live = false;
    };
  }, [days]);
  useEffect(() => load(), [load, attempt]);

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1 className="page-title">Usage</h1>
          <p className="page-sub">What your tasks have cost. Only real AI calls are counted; simulated steps cost nothing.</p>
        </div>
        <div className="segmented" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button key={r} type="button" className="segment" aria-pressed={days === r} onClick={() => setDays(r)}>
              {rangeLabel(r)}
            </button>
          ))}
        </div>
      </header>

      {view.state === "loading" && <p className="muted" role="status">Loading usage…</p>}
      {view.state === "error" && (
        <div className="form-error" role="alert">
          {view.message}{" "}
          <button type="button" className="button button-quiet" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}
      {view.state === "ok" && (
        <>
          <UsageTiles usage={view.data} />
          {!hasUsage(view.data) ? (
            <section className="panel empty">
              <h2 className="panel-title">No AI spend in this period</h2>
              <p className="muted">Costs appear here after a task runs with a real AI key. Tasks run without one are simulated and free.</p>
            </section>
          ) : (
            <>
              <section className="panel" aria-label="Daily spend">
                <p className="muted chart-range">{view.data.from} to {view.data.to}</p>
                <Chart spec={dailySpec(view.data)} />
              </section>

              <div className="two-col">
                <section className="panel" aria-labelledby="agent-title">
                  <h2 id="agent-title" className="panel-title">By agent</h2>
                  <table className="usage-table">
                    <thead><tr><th scope="col">Agent</th><th scope="col" className="num">Spent</th><th scope="col" className="num">Calls</th><th scope="col"><span className="visually-hidden">Share</span></th></tr></thead>
                    <tbody>
                      {view.data.byAgent.map((a) => (
                        <tr key={a.agent}><th scope="row">{agentLabel(a.agent)}</th><td className="num">{formatCost(a.cost)}</td><td className="num">{a.calls}</td><td><Share value={a.share} /></td></tr>
                      ))}
                    </tbody>
                  </table>
                </section>
                <section className="panel" aria-labelledby="model-title">
                  <h2 id="model-title" className="panel-title">By model</h2>
                  <table className="usage-table">
                    <thead><tr><th scope="col">Model</th><th scope="col" className="num">Spent</th><th scope="col" className="num">Tokens</th><th scope="col"><span className="visually-hidden">Share</span></th></tr></thead>
                    <tbody>
                      {view.data.byModel.map((m) => (
                        <tr key={`${m.provider}/${m.model}`}><th scope="row">{m.model}<span className="muted block">{m.provider}</span></th><td className="num">{formatCost(m.cost)}</td><td className="num">{formatTokens(m.inputTokens + m.outputTokens)}</td><td><Share value={m.share} /></td></tr>
                      ))}
                    </tbody>
                  </table>
                </section>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
