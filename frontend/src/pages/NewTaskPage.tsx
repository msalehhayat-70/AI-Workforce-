import { useCallback, useEffect, useId, useRef, useState, type ChangeEvent, type FormEvent } from "react";

import { ApiError } from "../api/client";
import { checkCsvFile, deleteFile, formatBytes, uploadFile, type UploadedFile } from "../api/files";
import { createTask } from "../api/tasks";
import { DeliverySection } from "../components/DeliverySection";
import { checkDelivery, deliveryCreateError, type DeliveryChoice } from "../lib/approvals";
import { navigate } from "../lib/router";

import { isRateLimited, RATE_LIMITED_MESSAGE } from "../lib/errors";
import { needsConfirm, templateFromSearch, TEMPLATES, type Template } from "../lib/templates";

const MIN = 10;
const MAX = 5000;
function describeUpload(err: unknown): string {
  if (!(err instanceof ApiError)) return "Could not upload the file. Try again.";
  if (isRateLimited(err.status, err.code)) return RATE_LIMITED_MESSAGE;
  if (err.code === "NETWORK_ERROR") return "Cannot reach the server. Check that the backend is running, then try again.";
  if (err.code === "TOO_MANY_FILES") return "You already have several uploaded files that no task uses. Create a task with one of them, or remove it, first.";
  if (err.code === "FILE_TOO_LARGE" || err.code === "FILE_TYPE_NOT_ALLOWED" || err.code === "FILE_INVALID") return err.message; // server ka saaf, user ke liye likha hua jawab
  return "Could not upload the file. Try again.";
}

function describe(err: unknown): string {
  if (!(err instanceof ApiError)) return "Something went wrong. Try again.";
  if (isRateLimited(err.status, err.code)) return RATE_LIMITED_MESSAGE;
  if (err.code === "FILE_NOT_FOUND" || err.code === "FILE_IN_USE") return "The attached file is no longer available. Remove it and attach it again.";
  if (err.code === "TOO_MANY_ACTIVE_TASKS") return "You have too many active tasks. Finish or cancel one, then try again.";
  if (err.code === "NETWORK_ERROR") return "Cannot reach the server. Check that the backend is running, then try again.";
  if (err.code === "VALIDATION_ERROR") return "Check the task description and budget, then try again.";
  return "Could not create the task. Try again.";
}

export function NewTaskPage() {
  const ids = { request: useId(), budget: useId(), file: useId() };
  const [startTemplate] = useState(() => templateFromSearch(window.location.search));
  const [request, setRequest] = useState(startTemplate?.request ?? "");
  const [budget, setBudget] = useState(startTemplate?.budget ?? "0.50");
  const [applied, setApplied] = useState<Template | undefined>(startTemplate);
  const [pendingTemplate, setPendingTemplate] = useState<Template | null>(null);
  const [errors, setErrors] = useState<{ request?: string; budget?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [file, setFile] = useState<UploadedFile | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [choice, setChoice] = useState<DeliveryChoice>({ kind: "none" });
  const [deliveryError, setDeliveryError] = useState<string | null>(null);
  const onChoice = useCallback((c: DeliveryChoice) => { setChoice(c); setDeliveryError(null); }, []);
  const fileRef = useRef<UploadedFile | null>(null);
  const submitted = useRef(false);
  const picker = useRef<HTMLInputElement | null>(null);

  // Task bane baghair page chhora to uploaded file hata do (best effort); task ban gaya to file task ke saath rehti hai.
  useEffect(
    () => () => {
      if (fileRef.current && !submitted.current) void deleteFile(fileRef.current.id).catch(() => undefined);
    },
    [],
  );

  async function onPick(e: ChangeEvent<HTMLInputElement>) {
    const chosen = e.currentTarget.files?.[0];
    e.currentTarget.value = ""; // wahi file dobara chunne par bhi change event aaye
    if (!chosen || uploading) return;
    setFileError(null);
    const problem = checkCsvFile(chosen.name, chosen.size);
    if (problem) return setFileError(problem);
    setUploading(true);
    try {
      const content = await chosen.text();
      const uploaded = await uploadFile(chosen.name, content);
      if (fileRef.current) void deleteFile(fileRef.current.id).catch(() => undefined); // pehli file badli gayi
      fileRef.current = uploaded;
      setFile(uploaded);
    } catch (err) {
      setFileError(describeUpload(err));
    } finally {
      setUploading(false);
    }
  }

  function removeFile() {
    const f = fileRef.current;
    fileRef.current = null;
    setFile(null);
    setFileError(null);
    if (f) void deleteFile(f.id).catch(() => undefined);
  }

  function chooseTemplate(tpl: Template) {
    if (needsConfirm(request, applied)) {
      setPendingTemplate(tpl);
      return;
    }
    applyTemplate(tpl);
  }
  function applyTemplate(tpl: Template) {
    setRequest(tpl.request);
    setBudget(tpl.budget);
    setApplied(tpl);
    setPendingTemplate(null);
    setErrors({});
  }

  const length = request.trim().length;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (pending || uploading) return;
    setFormError(null);
    const amount = Number(budget);
    const next: typeof errors = {};
    if (length < MIN) next.request = `Describe the task in at least ${MIN} characters.`;
    if (request.length > MAX) next.request = `Keep it under ${MAX} characters.`;
    if (!(amount > 0 && amount <= 20)) next.budget = "Enter an amount above $0 and up to $20.";
    setErrors(next);
    const delivery = checkDelivery(choice);
    if (!delivery.ok) setDeliveryError(delivery.message);
    if (Object.keys(next).length > 0 || !delivery.ok) return;

    setPending(true);
    try {
      const task = await createTask(request.trim(), amount, file?.id, delivery.body);
      submitted.current = true;
      navigate(`/tasks/${task.id}`);
    } catch (err) {
      setFormError((err instanceof ApiError && deliveryCreateError(err.code)) || describe(err));
      setPending(false);
    }
  }

  return (
    <div className="page">
      <h1 className="page-title">New task</h1>
      <p className="page-sub">Describe what you need done. The manager agent will turn it into a plan.</p>

      <p className="notice">
        Research, data analysis and writing run for real when the backend has an AI key (and a search key for research).
        Without them, and for the other agents, steps are simulated and labelled as such.
      </p>

      <section className="starters" aria-labelledby="templates-title">
        <h2 id="templates-title" className="starters-title">
          Start from a template
        </h2>
        <ul className="starter-list">
          {TEMPLATES.map((tpl) => (
            <li key={tpl.id}>
              <button
                type="button"
                className="starter-card"
                aria-pressed={applied?.id === tpl.id}
                onClick={() => chooseTemplate(tpl)}
              >
                <span className="starter-name">{tpl.title}</span>
                <span className="starter-sum">{tpl.summary}</span>
                <span className="starter-agents">{tpl.agents.join(", ")}</span>
              </button>
            </li>
          ))}
        </ul>
        {pendingTemplate && (
          <div className="starter-confirm" role="alert">
            <span>Replace what you have written with the “{pendingTemplate.title}” template?</span>
            <button type="button" className="button button-primary" onClick={() => applyTemplate(pendingTemplate)}>
              Replace
            </button>
            <button type="button" className="button button-quiet" onClick={() => setPendingTemplate(null)}>
              Keep mine
            </button>
          </div>
        )}
      </section>

      <form className="task-form" onSubmit={onSubmit} noValidate>
        {formError && (
          <p className="form-error" role="alert">
            {formError}
          </p>
        )}

        <div className="field">
          <label htmlFor={ids.request}>What should the team do?</label>
          <textarea
            id={ids.request}
            rows={7}
            value={request}
            onChange={(e) => setRequest(e.target.value)}
            aria-invalid={errors.request ? true : undefined}
            aria-describedby={`${ids.request}-hint`}
          />
          <div className="field-row">
            {errors.request ? (
              <p id={`${ids.request}-hint`} className="field-error">
                {errors.request}
              </p>
            ) : (
              <p id={`${ids.request}-hint`} className="field-hint">
                Be specific: goal, audience, format.
              </p>
            )}
            <span className={`counter${request.length > MAX ? " counter-over" : ""}`}>
              {request.length} / {MAX}
            </span>
          </div>
        </div>

        <div className="field">
          <span className="field-label" id={`${ids.file}-label`}>
            Data file <span className="muted">(optional, CSV)</span>
          </span>
          <input ref={picker} id={ids.file} className="visually-hidden" type="file" accept=".csv,text/csv" onChange={(e) => void onPick(e)} aria-labelledby={`${ids.file}-label`} aria-describedby={`${ids.file}-hint`} tabIndex={-1} />
          {file ? (
            <div className="file-chip" data-testid="file-chip">
              <span className="file-chip-name">{file.filename}</span>
              <span className="muted">
                {file.rows.toLocaleString("en-US")} row{file.rows === 1 ? "" : "s"}, {file.columns.length} column{file.columns.length === 1 ? "" : "s"}, {formatBytes(file.size_bytes)}
              </span>
              <button type="button" className="button button-quiet" onClick={removeFile} disabled={pending}>
                Remove
              </button>
            </div>
          ) : (
            <div>
              <button type="button" className="button" onClick={() => picker.current?.click()} disabled={uploading || pending} aria-describedby={`${ids.file}-hint`}>
                {uploading ? "Uploading…" : "Choose a CSV file"}
              </button>
            </div>
          )}
          {fileError ? (
            <p id={`${ids.file}-hint`} className="field-error" role="alert">
              {fileError}
            </p>
          ) : (
            <p id={`${ids.file}-hint`} className="field-hint">
              Up to 2 MB. The Data Analyst calculates the numbers in code. If an AI model writes the explanation, it only sees summary numbers and a few category names, never your rows.
            </p>
          )}
        </div>

        <DeliverySection onChange={onChoice} error={deliveryError} />

        <div className="field field-narrow">
          <label htmlFor={ids.budget}>Budget (USD)</label>
          <input
            id={ids.budget}
            inputMode="decimal"
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            aria-invalid={errors.budget ? true : undefined}
            aria-describedby={`${ids.budget}-hint`}
          />
          <p id={`${ids.budget}-hint`} className={errors.budget ? "field-error" : "field-hint"}>
            {errors.budget ?? "The task stops if its AI cost would pass this."}
          </p>
        </div>

        <div className="form-actions">
          <button type="submit" className="button button-primary" disabled={pending || uploading}>
            {pending ? "Creating…" : "Create task"}
          </button>
        </div>
      </form>
    </div>
  );
}
