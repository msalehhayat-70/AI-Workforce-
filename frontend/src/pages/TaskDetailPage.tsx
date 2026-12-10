import { useEffect, useState } from "react";

import { ApiError } from "../api/client";
import { cancelTask, getTask, getTaskEvents, type TaskDetail, type TaskEvent } from "../api/tasks";
import { StatusChip } from "../components/StatusChip";
import { Link } from "../lib/router";
import { mergeEvents, POLL_MS, shouldPoll } from "../lib/polling";
import { budgetUsed, formatCost, formatDate, formatUsd, TERMINAL } from "../lib/taskStatus";

const timeFmt = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });
const timeOf = (iso: string): string => timeFmt.format(new Date(iso));

type View = { state: "loading" } | { state: "missing" } | { state: "error" } | { state: "ok"; task: TaskDetail };

export function TaskDetailPage({ id }: { id: string }) {
  const [view, setView] = useState<View>({ state: "loading" });
  const [confirming, setConfirming] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [events, setEvents] = useState<TaskEvent[]>([]);

  useEffect(() => {
    let active = true;
    setView({ state: "loading" });
    setEvents([]);
    getTask(id).then(
      (task) => active && setView({ state: "ok", task }),
      (err: unknown) => active && setView(err instanceof ApiError && err.status === 404 ? { state: "missing" } : { state: "error" }),
    );
    getTaskEvents(id).then(
      (r) => active && setEvents(r.items),
      () => undefined, // activity list sirf madad ke liye hai, na aaye to page chalta rahe
    );
    return () => {
      active = false;
    };
  }, [id]);

  // Jab tak task badal sakta hai: har POLL_MS par naya status aur naye events.
  const polling = view.state === "ok" && shouldPoll(view.task.status);
  const lastEventId = events.length > 0 ? events[events.length - 1]!.id : 0;
  useEffect(() => {
    if (!polling) return;
    let active = true;
    const timer = window.setInterval(() => {
      // Dono saath apply hote hain: warna task "completed" hote hi polling band ho kar aakhri event (jaise "Task completed.") kho sakta hai.
      Promise.all([getTask(id), getTaskEvents(id, lastEventId)]).then(
        ([task, r]) => {
          if (!active) return;
          setEvents((old) => mergeEvents(old, r.items));
          setView((v) => (v.state === "ok" ? { state: "ok", task } : v));
        },
        () => undefined,
      );
    }, POLL_MS);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [polling, id, lastEventId]);

  async function onCancel() {
    setCancelling(true);
    setNotice(null);
    try {
      setView({ state: "ok", task: await cancelTask(id) });
      setConfirming(false);
      getTaskEvents(id, events.length > 0 ? events[events.length - 1]!.id : 0).then((r) => setEvents((old) => mergeEvents(old, r.items)), () => undefined);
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

      {t.result && (
        <section className="panel">
          <h2 className="panel-title">{t.result["demo"] === true ? "Demo result" : "Result"}</h2>
          <p className="request-text">
            {typeof t.result["message"] === "string"
              ? t.result["message"]
              : typeof t.result["error"] === "string"
                ? t.result["error"]
                : "The task finished."}
          </p>
          {typeof t.result["summary"] === "string" && (
            <p className="request-text">
              <strong>AI restatement of your request:</strong> {t.result["summary"]}
            </p>
          )}
        </section>
      )}

      <section className="panel">
        <h2 className="panel-title">AI usage</h2>
        {t.usage.calls === 0 ? (
          <p className="muted">No AI calls yet.</p>
        ) : (
          <>
            <p className="usage-line">
              <strong>{formatCost(t.usage.cost_usd)}</strong> of {formatUsd(t.budget_usd)} budget
            </p>
            <progress
              className="meter"
              max={1}
              value={budgetUsed(t.usage.cost_usd, t.budget_usd)}
              aria-label={`Budget used: ${formatCost(t.usage.cost_usd)} of ${formatUsd(t.budget_usd)}`}
            />
            <dl className="facts">
              <div><dt>AI calls</dt><dd>{t.usage.calls}</dd></div>
              <div><dt>Tokens in</dt><dd>{t.usage.input_tokens.toLocaleString()}</dd></div>
              <div><dt>Tokens out</dt><dd>{t.usage.output_tokens.toLocaleString()}</dd></div>
            </dl>
          </>
        )}
      </section>

      <section className="panel">
        <h2 className="panel-title">Activity</h2>
        {events.length === 0 ? (
          <p className="muted">No activity yet.</p>
        ) : (
          <ol className="activity" aria-live="polite">
            {events.map((e) => (
              <li key={e.id}>
                <span className="activity-time">{timeOf(e.created_at)}</span>
                <span>{e.message}</span>
              </li>
            ))}
          </ol>
        )}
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
