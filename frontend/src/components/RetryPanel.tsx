import { useId, useState, type FormEvent } from "react";

import { ApiError } from "../api/client";
import { retryTask, type TaskDetail } from "../api/tasks";
import { checkBudgetInput, failedOnBudget, keptLine, keptSteps, retryErrorMessage, suggestedBudget } from "../lib/retry";
import { formatUsd } from "../lib/taskStatus";

/** Failed task ke liye: complete steps bache rehte hain, baqi dobara chalte hain. Budget sirf barh sakta hai. */
export function RetryPanel({ task, onRetried }: { task: TaskDetail; onRetried: (t: TaskDetail) => void }) {
  const onBudget = failedOnBudget(task.result);
  const [text, setText] = useState(() => suggestedBudget(task.budget_usd, onBudget).toFixed(2));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const check = checkBudgetInput(text, task.budget_usd);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!check.ok) return;
    setBusy(true);
    setError(null);
    try {
      onRetried(await retryTask(task.id, check.value));
    } catch (err) {
      setError(err instanceof ApiError ? retryErrorMessage(err.status, err.code) : retryErrorMessage(0, ""));
      setBusy(false);
    }
  }

  return (
    <section className="panel retry" aria-labelledby={`${id}-t`}>
      <h2 className="panel-title" id={`${id}-t`}>Retry this task</h2>
      <p className="request-text">{keptLine(keptSteps(task.steps))}</p>
      {onBudget && <p className="sample-banner">The task stopped because it used its whole budget. Raise the budget to let it carry on.</p>}
      <form onSubmit={(e) => void submit(e)} noValidate>
        <div className="field">
          <label htmlFor={`${id}-b`}>Budget (USD)</label>
          <input
            id={`${id}-b`}
            inputMode="decimal"
            autoComplete="off"
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-invalid={!check.ok}
            aria-describedby={`${id}-h`}
          />
          <p id={`${id}-h`} className={check.ok ? "field-hint" : "field-error"}>
            {check.ok ? `Now ${formatUsd(task.budget_usd)}. You can keep it or raise it, not lower it. What was already spent still counts.` : check.message}
          </p>
        </div>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="form-actions">
          <button type="submit" className="button button-primary" disabled={busy || !check.ok}>
            {busy ? "Retrying…" : "Retry from the failed step"}
          </button>
        </div>
      </form>
    </section>
  );
}
