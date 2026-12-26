import { useCallback, useEffect, useId, useState, type FormEvent } from "react";

import { addMemory, deleteMemory, listMemories } from "../api/memory";
import { formatDate } from "../lib/taskStatus";
import { atLimit, checkNote, KIND_LABEL, memoryErrorMessage, type MemoryKind, type MemoryList } from "../lib/memory";

type View = { state: "loading" } | { state: "error"; message: string } | { state: "ok"; data: MemoryList };

export function MemoryPage() {
  const ids = { text: useId(), kind: useId() };
  const [view, setView] = useState<View>({ state: "loading" });
  const [text, setText] = useState("");
  const [kind, setKind] = useState<MemoryKind>("preference");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);

  const load = useCallback(() => {
    listMemories().then(
      (data) => setView({ state: "ok", data }),
      (e: unknown) => setView({ state: "error", message: memoryErrorMessage(e) }),
    );
  }, []);
  useEffect(load, [load]);

  const data = view.state === "ok" ? view.data : null;
  const full = data ? atLimit(data.items.length, data.limit) : false;

  async function onAdd(e: FormEvent) {
    e.preventDefault();
    if (!data || busy) return;
    const problem = checkNote(text, data.maxContent);
    setFieldError(problem);
    if (problem) return;
    setBusy(true);
    setNotice(null);
    try {
      await addMemory(kind, text.trim());
      setText("");
      setNotice({ tone: "ok", text: "Note saved." });
      load();
    } catch (err) {
      setNotice({ tone: "error", text: memoryErrorMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(id: string) {
    if (removing) return;
    setRemoving(id);
    setNotice(null);
    try {
      await deleteMemory(id);
      setNotice({ tone: "ok", text: "Note deleted." });
      load();
    } catch (err) {
      setNotice({ tone: "error", text: memoryErrorMessage(err) });
    } finally {
      setRemoving(null);
    }
  }

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1 className="page-title">Memory</h1>
          <p className="page-sub">Notes you keep about how you like things done. You can read and delete every one.</p>
        </div>
      </header>

      <p className="notice">Agents do not read these notes yet. For now they are a place to keep your preferences; using them in tasks is planned.</p>

      {notice && (
        <p className={notice.tone === "ok" ? "flash" : "form-error"} role={notice.tone === "ok" ? "status" : "alert"}>
          {notice.text}
        </p>
      )}

      <form className="panel memory-form" onSubmit={onAdd} noValidate>
        <h2 className="panel-title">Add a note</h2>
        <div className="field">
          <label htmlFor={ids.kind}>Type</label>
          <select id={ids.kind} value={kind} onChange={(e) => setKind(e.target.value as MemoryKind)} disabled={full || busy}>
            <option value="preference">Preference</option>
            <option value="note">Note</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor={ids.text}>Note</label>
          <textarea
            id={ids.text}
            rows={3}
            value={text}
            maxLength={data ? data.maxContent + 200 : undefined}
            onChange={(e) => setText(e.target.value)}
            disabled={full || busy}
            aria-invalid={fieldError ? true : undefined}
            aria-describedby={`${ids.text}-hint`}
          />
          <p id={`${ids.text}-hint`} className={fieldError ? "field-error" : "field-hint"}>
            {fieldError ?? (full ? "You have reached the note limit. Delete one to add another." : `Up to ${data?.maxContent ?? 500} characters. ${text.trim().length} used.`)}
          </p>
        </div>
        <div className="form-actions">
          <button type="submit" className="button button-primary" disabled={full || busy || !data}>
            {busy ? "Saving…" : "Save note"}
          </button>
        </div>
      </form>

      <section className="panel" aria-labelledby="notes-title">
        <div className="panel-head">
          <h2 id="notes-title" className="panel-title">Your notes</h2>
          {data && <span className="muted">{data.items.length} of {data.limit}</span>}
        </div>
        {view.state === "loading" && <p className="muted" role="status">Loading notes…</p>}
        {view.state === "error" && (
          <p className="form-error" role="alert">
            {view.message}{" "}
            <button type="button" className="button button-quiet" onClick={load}>Try again</button>
          </p>
        )}
        {data && data.items.length === 0 && <p className="muted">No notes yet. Add your first one above.</p>}
        {data && data.items.length > 0 && (
          <ul className="memory-list">
            {data.items.map((m) => (
              <li key={m.id} className="memory-item">
                <div className="memory-body">
                  <span className="tag">{KIND_LABEL[m.kind]}</span>
                  <p className="memory-text">{m.content}</p>
                  <span className="muted">Saved {formatDate(m.createdAt)}</span>
                </div>
                <button type="button" className="button button-danger" onClick={() => void onDelete(m.id)} disabled={removing !== null} aria-label={`Delete note: ${m.content.slice(0, 40)}`}>
                  {removing === m.id ? "Deleting…" : "Delete"}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
