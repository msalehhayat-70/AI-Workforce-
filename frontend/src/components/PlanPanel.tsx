import type { TaskDetail, TaskStep } from "../api/tasks";
import { parseResearch, safeUrl, type ResearchView } from "../lib/research";
import { agentColorVar, agentLabel, dependsLabel, orderSteps, parsePlan, sourceLabel, stepStatusLabel } from "../lib/plan";

/** Manager ka plan aur uske steps. Agents abhi judey nahi, is liye steps "Waiting"/"Not run" rehte hain. */
export function PlanPanel({ task, finished }: { task: TaskDetail; finished: boolean }) {
  const plan = parsePlan(task.plan);
  const steps = orderSteps(task.steps, task.plan);
  const taskIsDemo = task.result?.["demo"] === true;
  /** Step ka apna `simulated` flag sab se sacha hai; na ho (purana data) to task ke demo flag par. */
  const isSimulated = (s: TaskStep): boolean =>
    typeof s.output?.["simulated"] === "boolean" ? s.output["simulated"] === true : taskIsDemo;

  return (
    <>
      <section className="panel">
        <h2 className="panel-title">Plan</h2>
        {plan === null ? (
          <p className="muted">
            {finished ? "No plan was made for this task." : "The Manager has not made a plan yet."}
          </p>
        ) : (
          <>
            <p className="request-text">{plan.goal}</p>
            <dl className="facts">
              {plan.deliverable && <div><dt>Deliverable</dt><dd>{plan.deliverable}</dd></div>}
              <div><dt>Steps</dt><dd>{plan.stepCount}</dd></div>
              {plan.source && <div><dt>Made by</dt><dd>{sourceLabel(plan.source)}</dd></div>}
            </dl>
            {plan.successCriteria.length > 0 && (
              <>
                <h3 className="panel-sub">Done when</h3>
                <ul className="criteria">
                  {plan.successCriteria.map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
      </section>

      <section className="panel">
        <h2 className="panel-title">Steps</h2>
        {steps.length === 0 ? (
          <p className="muted">{finished ? "No steps ran for this task." : "Steps appear here once the Manager has made a plan."}</p>
        ) : (
          <ol className="plan-steps">
            {steps.map((s) => {
              const after = dependsLabel(s.depends_on);
              const simulated = isSimulated(s);
              const research = s.agent === "research" ? parseResearch(s.output) : null;
              return (
                <li key={s.id} className="plan-step" style={{ ["--agent" as string]: agentColorVar(s.agent) }}>
                  <div className="plan-step-head">
                    <span className="agent-tag">{agentLabel(s.agent)}</span>
                    <span className="plan-step-key">{s.step_key}</span>
                    {after && <span className="muted plan-step-after">{after}</span>}
                    <span className={`step-status step-${s.status}${simulated && s.status === "completed" ? " is-simulated" : ""}`}>{stepStatusLabel(s.status, task.status, simulated)}</span>
                  </div>
                  <p className="plan-step-text">{s.instruction}</p>
                  {s.error && (s.status === "failed" || s.status === "skipped") && <p className="step-error">{s.error}</p>}
                  {research && <ResearchOutput view={research} />}
                </li>
              );
            })}
          </ol>
        )}
      </section>
    </>
  );
}

function ResearchOutput({ view }: { view: ResearchView }) {
  return (
    <details className="research">
      <summary>
        Research findings <span className="muted">({view.sources.length} source{view.sources.length === 1 ? "" : "s"})</span>
      </summary>
      {view.simulated && <p className="sample-banner">Sample data only: no real web search or AI model was used.</p>}
      <p className="research-summary">{view.summary}</p>
      {view.findings.length > 0 && (
        <ul className="research-findings">
          {view.findings.map((f) => (
            <li key={f.claim}>
              {f.claim}{" "}
              {f.sources.map((id) => (
                <a key={id} className="cite" href={`#src-${id}`}>
                  {id}
                </a>
              ))}
            </li>
          ))}
        </ul>
      )}
      {view.gaps.length > 0 && (
        <>
          <h3 className="panel-sub">Not covered</h3>
          <ul className="criteria">
            {view.gaps.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        </>
      )}
      <h3 className="panel-sub">Sources</h3>
      <ol className="research-sources">
        {view.sources.map((s) => {
          const href = safeUrl(s.url);
          return (
            <li key={s.id} id={`src-${s.id}`}>
              <span className="cite">{s.id}</span>{" "}
              {href ? (
                <a href={href} target="_blank" rel="noopener noreferrer nofollow">
                  {s.title}
                </a>
              ) : (
                <span>{s.title}</span>
              )}
              {s.snippet && <p className="muted source-snippet">{s.snippet}</p>}
            </li>
          );
        })}
      </ol>
    </details>
  );
}
