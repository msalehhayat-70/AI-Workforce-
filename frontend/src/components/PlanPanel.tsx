import type { TaskDetail } from "../api/tasks";
import { agentColorVar, agentLabel, dependsLabel, orderSteps, parsePlan, sourceLabel, stepStatusLabel } from "../lib/plan";

/** Manager ka plan aur uske steps. Agents abhi judey nahi, is liye steps "Waiting"/"Not run" rehte hain. */
export function PlanPanel({ task, finished }: { task: TaskDetail; finished: boolean }) {
  const plan = parsePlan(task.plan);
  const steps = orderSteps(task.steps, task.plan);
  const simulated = task.result?.["demo"] === true;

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
              return (
                <li key={s.id} className="plan-step" style={{ ["--agent" as string]: agentColorVar(s.agent) }}>
                  <div className="plan-step-head">
                    <span className="agent-tag">{agentLabel(s.agent)}</span>
                    <span className="plan-step-key">{s.step_key}</span>
                    {after && <span className="muted plan-step-after">{after}</span>}
                    <span className={`step-status step-${s.status}${simulated && s.status === "completed" ? " is-simulated" : ""}`}>{stepStatusLabel(s.status, task.status, simulated)}</span>
                  </div>
                  <p className="plan-step-text">{s.instruction}</p>
                </li>
              );
            })}
          </ol>
        )}
      </section>
    </>
  );
}
