import { useCallback, useEffect, useState } from "react";

import { getDbHealth, getHealth } from "../api/auth";
import { ApiError } from "../api/client";
import type { User } from "../api/types";
import { Roster } from "../components/Roster";

type Check<T> = { state: "loading" } | { state: "ok"; data: T } | { state: "down"; message: string };

function useCheck<T>(fetcher: () => Promise<T>): [Check<T>, () => void] {
  const [check, setCheck] = useState<Check<T>>({ state: "loading" });

  const run = useCallback(() => {
    setCheck({ state: "loading" });
    fetcher().then(
      (data) => setCheck({ state: "ok", data }),
      (err: unknown) =>
        setCheck({
          state: "down",
          message: err instanceof ApiError && err.code === "NETWORK_ERROR" ? "Cannot reach the server" : "Not responding",
        }),
    );
  }, [fetcher]);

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

export function OverviewPage({ user }: { user: User }) {
  const [api, recheckApi] = useCheck(getHealth);
  const [db, recheckDb] = useCheck(getDbHealth);

  const recheck = () => {
    recheckApi();
    recheckDb();
  };

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1 className="page-title">Welcome, {user.name.split(" ")[0]}</h1>
          <p className="page-sub">Your workforce is set up. Task submission arrives in an upcoming release.</p>
        </div>
      </header>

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
        <Roster soon />
      </section>
    </div>
  );
}
