import { useId, useState } from "react";

import { ApiError } from "../api/client";
import { downloadReport } from "../api/report";
import { FORMAT_LABEL, reportErrorMessage, type ReportFormat } from "../lib/report";

/** Tayyar task ka report: PDF ya Word. Simulated natija ho to report bhi saaf "Simulated" likhti hai. */
export function ReportPanel({ taskId, simulated }: { taskId: string; simulated: boolean }) {
  const id = useId();
  const [busy, setBusy] = useState<ReportFormat | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function get(format: ReportFormat) {
    setBusy(format);
    setError(null);
    setDone(null);
    try {
      setDone(await downloadReport(taskId, format));
    } catch (err) {
      setError(err instanceof ApiError ? reportErrorMessage(err.status, err.code) : reportErrorMessage(0, ""));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="panel report" aria-labelledby={`${id}-t`}>
      <h2 className="panel-title" id={`${id}-t`}>Report</h2>
      <p className="muted">
        A formatted copy of this task: the request, each agent’s work, sources and numbers.
        {simulated && " This task used simulated sample content, and the report says so."}
      </p>
      <div className="report-actions">
        {(["pdf", "docx"] as const).map((f) => (
          <button key={f} type="button" className="button" disabled={busy !== null} onClick={() => void get(f)}>
            {busy === f ? "Preparing…" : `Download ${FORMAT_LABEL[f]}`}
          </button>
        ))}
      </div>
      {done && <p className="report-done" role="status">Downloaded {done}.</p>}
      {error && <p className="form-error" role="alert">{error}</p>}
    </section>
  );
}
