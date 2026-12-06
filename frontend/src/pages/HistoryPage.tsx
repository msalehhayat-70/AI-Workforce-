import { useEffect, useState } from "react";

import { ApiError } from "../api/client";
import { listTasks, type TaskList, type TaskStatus } from "../api/tasks";
import { StatusChip } from "../components/StatusChip";
import { Link } from "../lib/router";
import { formatDate, STATUS_LABEL, STATUS_ORDER } from "../lib/taskStatus";

const PAGE_SIZE = 10;

type View = { state: "loading" } | { state: "error"; message: string } | { state: "ok"; data: TaskList };

export function HistoryPage() {
  const [status, setStatus] = useState<TaskStatus | "">("");
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [view, setView] = useState<View>({ state: "loading" });
  const [retry, setRetry] = useState(0);

  // Search box: typing rukne ke 300ms baad hi request.
  useEffect(() => {
    const t = window.setTimeout(() => {
      setQ(input);
      setPage(1);
    }, 300);
    return () => window.clearTimeout(t);
  }, [input]);

  useEffect(() => {
    let active = true;
    setView({ state: "loading" });
    listTasks({ status, q, page, pageSize: PAGE_SIZE }).then(
      (data) => active && setView({ state: "ok", data }),
      (err: unknown) =>
        active &&
        setView({
          state: "error",
          message: err instanceof ApiError && err.code === "NETWORK_ERROR" ? "Cannot reach the server." : "Could not load your tasks.",
        }),
    );
    return () => {
      active = false;
    };
  }, [status, q, page, retry]);

  const filtered = status !== "" || q.trim() !== "";
  const pages = view.state === "ok" ? Math.max(1, Math.ceil(view.data.total / PAGE_SIZE)) : 1;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1 className="page-title">History</h1>
          <p className="page-sub">Every task you have created.</p>
        </div>
        <Link to="/tasks/new" className="button button-primary">
          New task
        </Link>
      </div>

      <div className="toolbar">
        <div className="field">
          <label htmlFor="task-search">Search</label>
          <input id="task-search" type="search" value={input} onChange={(e) => setInput(e.target.value)} placeholder="Title or description" />
        </div>
        <div className="field">
          <label htmlFor="task-status">Status</label>
          <select
            id="task-status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value as TaskStatus | "");
              setPage(1);
            }}
          >
            <option value="">All statuses</option>
            {STATUS_ORDER.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s]}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div aria-live="polite">
        {view.state === "loading" && <p className="muted">Loading tasks…</p>}

        {view.state === "error" && (
          <div className="panel empty">
            <p role="alert">{view.message}</p>
            <button type="button" className="button" onClick={() => setRetry((n) => n + 1)}>
              Try again
            </button>
          </div>
        )}

        {view.state === "ok" && view.data.items.length === 0 && (
          <div className="panel empty">
            {filtered ? (
              <p>No tasks match these filters.</p>
            ) : (
              <>
                <p>You have not created any tasks yet.</p>
                <Link to="/tasks/new" className="button button-primary">
                  Create your first task
                </Link>
              </>
            )}
          </div>
        )}

        {view.state === "ok" && view.data.items.length > 0 && (
          <>
            <ul className="task-list">
              {view.data.items.map((t) => (
                <li key={t.id}>
                  <Link to={`/tasks/${t.id}`} className="task-row">
                    <span className="task-row-title">{t.title}</span>
                    <StatusChip status={t.status} />
                    <span className="task-row-date">{formatDate(t.created_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
            <nav className="pager" aria-label="Pages">
              <button type="button" className="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Previous
              </button>
              <span>
                Page {view.data.page} of {pages} · {view.data.total} tasks
              </span>
              <button type="button" className="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                Next
              </button>
            </nav>
          </>
        )}
      </div>
    </div>
  );
}
