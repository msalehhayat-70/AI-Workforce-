import { useCallback, useEffect, useRef, useState } from "react";

import { approve, listApprovals, reject, resend, type Filter } from "../api/approvals";
import { ApiError } from "../api/client";
import { approvalErrorMessage, canDecide, canResend, deliveryLabel, deliveryLine, deliveryTone, needsPolling, type Approval } from "../lib/approvals";
import { Link } from "../lib/router";

const TABS: { id: Filter; label: string }[] = [
  { id: "pending", label: "To review" },
  { id: "decided", label: "Decided" },
];

function ApprovalCard({ a, busy, onAct }: { a: Approval; busy: boolean; onAct: (verb: "approve" | "reject" | "resend", a: Approval) => void }) {
  const tone = deliveryTone(a);
  return (
    <article className="panel approval" aria-labelledby={`ap-${a.id}`} data-status={a.status} data-delivery={a.deliveryStatus}>
      <header className="approval-head">
        <div>
          <h2 className="panel-title" id={`ap-${a.id}`}>{a.subject}</h2>
          <p className="muted"><Link to={`/tasks/${a.taskId}`}>{a.taskTitle}</Link></p>
        </div>
        <span className={`delivery-chip delivery-${tone}`}>{deliveryLabel(a)}</span>
      </header>
      <dl className="approval-meta">
        <div><dt>Channel</dt><dd>{a.channel === "email" ? "Email" : "Webhook"}</dd></div>
        {a.to && <div><dt>To</dt><dd>{a.to}</dd></div>}
      </dl>
      {a.sample && <p className="sample-banner">This result is a sample made with simulated data. It is not a real analysis. It will be marked as a sample when sent.</p>}
      <pre className="approval-body" tabIndex={0} aria-label="Message that will be sent">{a.body}</pre>
      <p className={`approval-line approval-line-${tone}`} role="status">{deliveryLine(a)}</p>
      <div className="approval-actions">
        {canDecide(a) && (
          <>
            <button type="button" className="button button-primary" disabled={busy} onClick={() => onAct("approve", a)}>Approve and send</button>
            <button type="button" className="button" disabled={busy} onClick={() => onAct("reject", a)}>Don’t send</button>
          </>
        )}
        {canResend(a) && <button type="button" className="button" disabled={busy} onClick={() => onAct("resend", a)}>Send again</button>}
      </div>
    </article>
  );
}

export function ApprovalsPage() {
  const [tab, setTab] = useState<Filter>("pending");
  const [items, setItems] = useState<Approval[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const alive = useRef(true);

  const load = useCallback(async (which: Filter, clearError = true) => {
    try {
      const list = await listApprovals(which);
      if (alive.current) { setItems(list); if (clearError) setError(null); }
    } catch (err) {
      if (alive.current) setError(err instanceof ApiError ? approvalErrorMessage(err.status, err.code) : approvalErrorMessage(0, ""));
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    setItems(null);
    void load(tab);
    return () => { alive.current = false; };
  }, [tab, load]);

  // Queued/sending wali approvals dikh rahi hon to thori der baad dobara dekho (status Sent/Failed ban jaye).
  useEffect(() => {
    if (!items || !needsPolling(items)) return;
    const t = window.setTimeout(() => void load(tab), 2000);
    return () => window.clearTimeout(t);
  }, [items, tab, load]);

  async function onAct(verb: "approve" | "reject" | "resend", a: Approval) {
    setBusy(a.id);
    setError(null);
    try {
      await { approve, reject, resend }[verb](a.id);
    } catch (err) {
      setError(err instanceof ApiError ? approvalErrorMessage(err.status, err.code) : approvalErrorMessage(0, ""));
    } finally {
      await load(tab, false); // refresh ke baad bhi action ka error dikhta rahe
      if (alive.current) setBusy(null);
    }
  }

  return (
    <div className="page">
      <h1 className="page-title">Approvals</h1>
      <p className="page-sub">Results that are ready to send. Nothing leaves the system until you approve it here.</p>
      <div className="tabs" role="tablist" aria-label="Approvals">
        {TABS.map((t) => (
          <button key={t.id} role="tab" type="button" className="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}>{t.label}</button>
        ))}
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      {items === null && !error && <p className="muted" role="status">Loading…</p>}
      {items !== null && items.length === 0 && (
        <p className="empty" data-testid="approvals-empty">
          {tab === "pending" ? "Nothing to review. When a task with delivery finishes, its result waits here for you." : "No decided approvals yet."}
        </p>
      )}
      <div className="approval-list">
        {items?.map((a) => <ApprovalCard key={a.id} a={a} busy={busy === a.id} onAct={(v, x) => void onAct(v, x)} />)}
      </div>
    </div>
  );
}
