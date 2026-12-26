import { useCallback, useEffect, useState } from "react";

import { listApprovals } from "../api/approvals";
import { getDbHealth, getHealth } from "../api/auth";
import { ApiError } from "../api/client";
import { listTasks, type TaskList } from "../api/tasks";
import type { User } from "../api/types";
import { getUsage } from "../api/usage";
import { Roster } from "../components/Roster";
import { StatusChip } from "../components/StatusChip";
import { UsageTiles } from "../components/UsageTiles";
import { Link } from "../lib/router";
import { TEMPLATES } from "../lib/templates";
import { formatDate } from "../lib/taskStatus";
import { usageErrorMessage, type Usage } from "../lib/usage";

type Check<T> = { state: "loading" } | { state: "ok"; data: T } | { state: "down"; message: string };

function useCheck<T>(fetcher: () => Promise<T>, describe?: (e: unknown) => string): [Check<T>, () => void] {
  const [check, setCheck] = useState<Check<T>>({ state: "loading" });

  const run = useCallback(() => {
    setCheck({ state: "loading" });
    fetcher().then(
      (data) => setCheck({ state: "ok", data }),
      (err: unknown) =>
        setCheck({
          state: "down",
          message: describe ? describe(err) : err instanceof ApiError && err.code === "NETWORK_ERROR" ? "Cannot reach the server" : "Not responding",
        }),
    );
  }, [fetcher, describe]);

  useEffect(run, [run]);
  return [check, run];
}

function StatusRow({ label, check, detail }: { label: string; check: Check<unknown>; detail: string }) {
  const text = check.state === "loading" ? "Checking…" : check.state === "ok" ? detail : check.message;
  return (
    <li className="status-row">
      <span className={`status-dot status-${check.state}`} aria-hidden="true" />
      <span className="status-label">{label}</span>
      <span className="status-detail" aria-live="polite">
        {text}
      </span>
    </li>
  );
}

// describe/fetcher module-level hain: inline lambda har render naya hota aur useCheck ko bar bar chalata (infinite loop).
const recentError = () => "Could not load your tasks.";
const noMessage = () => "";
const fetchUsage = () => getUsage(30);
const fetchRecent = () => listTasks({ pageSize: 5 });
const fetchPending = async () => (await listApprovals("pending")).length;

export function OverviewPage({ user }: { user: User }) {
  const [api, recheckApi] = useCheck(getHealth);
  const [db, recheckDb] = useCheck(getDbHealth);
  const [usage, retryUsage] = useCheck<Usage>(fetchUsage, usageErrorMessage);
  const [recent, retryRecent] = useCheck<TaskList>(fetchRecent, recentError);
  const [pending] = useCheck<number>(fetchPending, noMessage);

  const recheck = () => {
    recheckApi();
    recheckDb();
  };

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1 className="page-title">Welcome, {user.name.split(" ")[0]}</h1>
          <p className="page-sub">Your last 30 days at a glance.</p>
        </div>
        <Link to="/tasks/new" className="button button-primary">
          New task
        </Link>
      </header>

      {usage.state === "ok" ? (
        <UsageTiles usage={usage.data} pendingApprovals={pending.state === "ok" ? pending.data : undefined} />
      ) : usage.state === "loading" ? (
        <p className="muted" role="status">Loading your summary…</p>
      ) : (
        <p className="form-error" role="alert">
          {usage.message}{" "}
          <button type="button" className="button button-quiet" onClick={retryUsage}>Try again</button>
        </p>
      )}

      <section className="panel" aria-labelledby="recent-title">
        <div className="panel-head">
          <h2 id="recent-title" className="panel-title">Recent tasks</h2>
          <Link to="/tasks" className="button button-quiet">All tasks</Link>
        </div>
        {recent.state === "loading" && <p className="muted" role="status">Loading…</p>}
        {recent.state === "down" && (
          <p className="form-error" role="alert">
            {recent.message}{" "}
            <button type="button" className="button button-quiet" onClick={retryRecent}>Try again</button>
          </p>
        )}
        {recent.state === "ok" && recent.data.items.length === 0 && (
          <p className="muted">No tasks yet. Pick a template below to start one.</p>
        )}
        {recent.state === "ok" && recent.data.items.length > 0 && (
          <ul className="recent-list">
            {recent.data.items.map((t) => (
              <li key={t.id}>
                <Link to={`/tasks/${t.id}`} className="recent-row">
                  <span className="recent-title">{t.title}</span>
                  <span className="recent-meta">
                    <span className="recent-date">{formatDate(t.created_at)}</span>
                    <StatusChip status={t.status} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel" aria-labelledby="start-title">
        <div className="panel-head">
          <h2 id="start-title" className="panel-title">Start from a template</h2>
        </div>
        <div className="quick-links">
          {TEMPLATES.map((t) => (
            <Link key={t.id} to={`/tasks/new?template=${t.id}`} className="button button-quiet">
              {t.title}
            </Link>
          ))}
        </div>
      </section>

      <section className="panel" aria-labelledby="status-title">
        <div className="panel-head">
          <h2 id="status-title" className="panel-title">
            System status
          </h2>
          <button type="button" className="button button-quiet" onClick={recheck}>
            Check again
          </button>
        </div>
        <ul className="status-list">
          <StatusRow
            label="API"
            check={api}
            detail={api.state === "ok" ? `Running, version ${api.data.version} (${api.data.environment})` : ""}
          />
          <StatusRow label="Database" check={db} detail="Connected" />
        </ul>
      </section>

      <section className="panel" aria-labelledby="workforce-title">
        <div className="panel-head">
          <h2 id="workforce-title" className="panel-title">
            Your workforce
          </h2>
        </div>
        <Roster />
      </section>
    </div>
  );
}
