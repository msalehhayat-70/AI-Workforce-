import { useEffect, useState } from "react";

import { ApiError } from "../api/client";
import { cancelTask, getTask, type TaskDetail } from "../api/tasks";
import { StatusChip } from "../components/StatusChip";
import { Link } from "../lib/router";
import { formatDate, formatUsd, TERMINAL } from "../lib/taskStatus";

type View = { state: "loading" } | { state: "missing" } | { state: "error" } | { state: "ok"; task: TaskDetail };

export function TaskDetailPage({ id }: { id: string }) {
  const [view, setView] = useState<View>({ state: "loading" });
  const [confirming, setConfirming] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setView({ state: "loading" });
    getTask(id).then(
      (task) => active && setView({ state: "ok", task }),
      (err: unknown) => active && setView(err instanceof ApiError && err.status === 404 ? { state: "missing" } : { state: "error" }),
    );
    return () => {
      active = false;
    };
  }, [id]);

  async function onCancel() {
    setCancelling(true);
    setNotice(null);
    try {
      setView({ state: "ok", task: await cancelTask(id) });
      setConfirming(false);
    } catch (err) {
      setNotice(
        err instanceof ApiError && err.code === "TASK_ALREADY_FINISHED"
          ? "This task has already finished, so it cannot be cancelled."
          : "Could not cancel the task. Try again.",
      );
    } finally {
      setCancelling(false);
    }
  }

  if (view.state === "loading") return <div className="page"><p className="muted" role="status">Loading task…</p></div>;

  if (view.state === "missing" || view.state === "error") {
    return (
      <div className="page">
        <h1 className="page-title">{view.state === "missing" ? "Task not found" : "Could not load the task"}</h1>
        <p className="page-sub">
          {view.state === "missing" ? "It may have been removed, or the link is wrong. " : "Check your connection and reload. "}
          <Link to="/tasks">Back to history</Link>
        </p>
      </div>
    );
  }

  const t = view.task;
  const finished = TERMINAL.includes(t.status);

  return (
    <div className="page">
      <p className="crumb">
        <Link to="/tasks">← History</Link>
      </p>
      <div className="page-head">
        <div>
          <h1 className="page-title">{t.title}</h1>
          <p className="page-sub">
            <StatusChip status={t.status} />
          </p>
        </div>
        {!finished && !confirming && (
          <button type="button" className="button button-danger" onClick={() => setConfirming(true)}>
            Cancel task
          </button>
        )}
      </div>

      {confirming && (
        <div className="panel confirm" role="group" aria-label="Confirm cancel">
          <p>Cancel this task? The agents will stop and it cannot be restarted.</p>
          <div className="form-actions">
            <button type="button" className="button button-danger" disabled={cancelling} onClick={() => void onCancel()}>
              {cancelling ? "Cancelling…" : "Yes, cancel task"}
            </button>
            <button type="button" className="button" disabled={cancelling} onClick={() => setConfirming(false)}>
              Keep task
            </button>
          </div>
        </div>
      )}
      {notice && <p className="form-error" role="alert">{notice}</p>}

      <section className="panel">
        <h2 className="panel-title">Request</h2>
        <p className="request-text">{t.request}</p>
        <dl className="facts">
          <div><dt>Created</dt><dd>{formatDate(t.created_at)}</dd></div>
          <div><dt>Budget</dt><dd>{formatUsd(t.budget_usd)}</dd></div>
          {t.completed_at && <div><dt>Finished</dt><dd>{formatDate(t.completed_at)}</dd></div>}
        </dl>
      </section>

      <section className="panel">
        <h2 className="panel-title">Steps</h2>
        {t.steps.length === 0 ? (
          <p className="muted">
            {finished
              ? "No steps ran for this task."
              : "No steps yet. The manager agent will add the plan here once the workforce is connected."}
          </p>
        ) : (
          <ol className="steps">
            {t.steps.map((s) => (
              <li key={s.id}>
                <strong>{s.agent}</strong> — {s.instruction} <span className="muted">({s.status})</span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
