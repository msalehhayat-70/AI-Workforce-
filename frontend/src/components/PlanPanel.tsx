import { useId, useState } from "react";

import type { TaskDetail, TaskStep } from "../api/tasks";
import { columnSummary, narrativeLabel, parseAnalysis, type AnalysisView } from "../lib/analysis";
import { Chart } from "./Chart";
import { inlineParts, parseContent, toBlocks, type ContentView } from "../lib/content";
import { lineLabel, parseDeveloper, toolLabel, statusLabel, summaryLine, type DevFile, type DevView } from "../lib/developer";
import { groupIssues, lengthNote, parseSeo, scoreBand, scoreLabel, severityLabel, type SeoView } from "../lib/seo";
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
              const content = s.agent === "content" ? parseContent(s.output) : null;
              const analysis = s.agent === "data_analyst" ? parseAnalysis(s.output) : null;
              const seo = s.agent === "seo" ? parseSeo(s.output) : null;
              const dev = s.agent === "developer" ? parseDeveloper(s.output) : null;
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
                  {analysis && <AnalysisOutput view={analysis} />}
                  {research && <ResearchOutput view={research} />}
                  {content && <ContentOutput view={content} />}
                  {seo && <SeoOutput view={seo} />}
                  {dev && <DeveloperOutput view={dev} />}
                </li>
              );
            })}
          </ol>
        )}
      </section>
    </>
  );
}

function AnalysisOutput({ view }: { view: AnalysisView }) {
  const uid = useId();
  return (
    <details className="research analysis" open>
      <summary>
        Data analysis: {view.filename}{" "}
        <span className="muted">
          ({view.rows.toLocaleString("en-US")} row{view.rows === 1 ? "" : "s"}, {view.columnCount} column{view.columnCount === 1 ? "" : "s"})
        </span>
      </summary>
      <p className="trust-line">Every number below was calculated by code from your file. {narrativeLabel(view.narrativeSource)}.</p>
      {view.raggedRows > 0 && (
        <p className="sample-banner">
          {view.raggedRows} row{view.raggedRows === 1 ? " had" : "s had"} a different number of cells than the header. Missing cells were left empty and extra cells were dropped.
        </p>
      )}
      {view.notes.map((n) => (
        <p key={n} className="sample-banner">
          {n}
        </p>
      ))}
      {view.summary && <p className="research-summary">{view.summary}</p>}
      {view.insights.length > 0 && (
        <>
          <h3 className="panel-sub">Key findings</h3>
          <ul className="research-findings">
            {view.insights.map((i) => (
              <li key={i.text}>
                {i.text}{" "}
                {i.facts.map((id) => (
                  <a key={id} className="cite" href={`#${uid}-${id}`}>
                    {id}
                  </a>
                ))}
              </li>
            ))}
          </ul>
        </>
      )}
      {view.charts.length > 0 && (
        <div className="chart-grid-wrap">
          {view.charts.map((c) => (
            <Chart key={c.id} spec={c} />
          ))}
        </div>
      )}
      {view.columns.length > 0 && (
        <>
          <h3 className="panel-sub">Columns</h3>
          <div className="chart-table-wrap">
            <table className="chart-table columns-table">
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Type</th>
                  <th scope="col" className="num">
                    Empty
                  </th>
                  <th scope="col">Summary</th>
                </tr>
              </thead>
              <tbody>
                {view.columns.map((c) => (
                  <tr key={c.name}>
                    <th scope="row">{c.name}</th>
                    <td>{c.type}</td>
                    <td className="num">{c.missing}</td>
                    <td>{columnSummary(c)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {view.facts.length > 0 && (
        <>
          <h3 className="panel-sub">The numbers behind this</h3>
          <ol className="research-sources fact-list">
            {view.facts.map((f) => (
              <li key={f.id} id={`${uid}-${f.id}`}>
                <span className="cite">{f.id}</span> {f.text}
              </li>
            ))}
          </ol>
        </>
      )}
    </details>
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

function Cited({ text, known }: { text: string; known: Set<string> }) {
  return (
    <>
      {inlineParts(text, known).map((p, i) =>
        p.kind === "cite" ? (
          <a key={i} className="cite" href={`#draft-src-${p.id}`}>
            {p.id}
          </a>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </>
  );
}

function ContentOutput({ view }: { view: ContentView }) {
  const known = new Set(view.sources.map((s) => s.id));
  const qaText = !view.qa
    ? "Quality check unclear"
    : view.needsReview
      ? `Needs your review (quality score ${view.qa.score})`
      : view.revisions > 0
        ? `Passed the quality check (score ${view.qa.score}) after ${view.revisions} revision${view.revisions === 1 ? "" : "s"}`
        : `Passed the quality check (score ${view.qa.score})`;
  return (
    <details className="research draft">
      <summary>
        Draft: {view.title} <span className={`qa-badge ${view.needsReview ? "qa-review" : "qa-pass"}`}>{qaText}</span>
      </summary>
      {view.simulated && <p className="sample-banner">Sample draft only: it is built from sample data, not from real research or a real AI model.</p>}
      {view.needsReview && view.qa && <p className="sample-banner">The draft did not pass the quality check after {view.revisions} revision{view.revisions === 1 ? "" : "s"}. Read it carefully before you use it.</p>}
      <div className="draft-body">
        {toBlocks(view.body).map((b, i) =>
          b.kind === "heading" ? (
            <h4 key={i} className="draft-heading">
              {b.text}
            </h4>
          ) : b.kind === "list" ? (
            <ul key={i}>
              {b.items.map((it, j) => (
                <li key={j}>
                  <Cited text={it} known={known} />
                </li>
              ))}
            </ul>
          ) : (
            <p key={i}>
              <Cited text={b.text} known={known} />
            </p>
          ),
        )}
      </div>
      {view.sources.length > 0 && (
        <>
          <h3 className="panel-sub">Sources used</h3>
          <ol className="research-sources">
            {view.sources.map((s) => {
              const href = safeUrl(s.url);
              return (
                <li key={s.id} id={`draft-src-${s.id}`}>
                  <span className="cite">{s.id}</span>{" "}
                  {href ? (
                    <a href={href} target="_blank" rel="noopener noreferrer nofollow">
                      {s.title}
                    </a>
                  ) : (
                    <span>{s.title}</span>
                  )}
                </li>
              );
            })}
          </ol>
        </>
      )}
      {view.qa && view.qa.issues.length > 0 && (
        <>
          <h3 className="panel-sub">Quality notes</h3>
          <ul className="criteria">
            {view.qa.issues.map((i, k) => (
              <li key={k}>
                <strong>{i.severity === "major" ? "Major: " : "Minor: "}</strong>
                {i.text}
              </li>
            ))}
          </ul>
        </>
      )}
      {view.reviews.length > 1 && (
        <>
          <h3 className="panel-sub">Revision history</h3>
          <ol className="criteria">
            {view.reviews.map((r) => (
              <li key={r.revisionNo}>
                {r.revisionNo === 0 ? "First draft" : `Revision ${r.revisionNo}`}: {r.verdict === "pass" ? "passed" : "did not pass"} (score {r.score})
                {r.issues.length > 0 && <span className="muted"> - {r.issues.map((i) => i.text).join(" ")}</span>}
              </li>
            ))}
          </ol>
        </>
      )}
    </details>
  );
}

function SeoOutput({ view }: { view: SeoView }) {
  const band = scoreBand(view.score);
  const groups = groupIssues(view.issues);
  return (
    <details className="research seo" open>
      <summary>
        SEO check <span className={`seo-score seo-${band}`}>{view.score} / 100: {scoreLabel(view.score)}</span>
      </summary>
      {view.simulated && <p className="sample-banner">This checks a sample draft, not real research or a real AI model.</p>}
      <p className="trust-line">
        {view.target === "html" ? "Checked the HTML you pasted." : "Checked the written draft."} Every problem below was found by code, not guessed by an AI.
      </p>
      <div className="seo-meter" role="img" aria-label={`SEO score ${view.score} out of 100`}>
        <span className={`seo-meter-fill seo-${band}`} style={{ width: `${view.score}%` }} />
      </div>
      {view.notes.map((n) => (
        <p key={n} className="sample-banner">
          {n}
        </p>
      ))}
      {groups.length === 0 ? (
        <p className="seo-clean">No problems found.</p>
      ) : (
        groups.map((g) => (
          <div key={g.severity} className="seo-group">
            <h3 className="panel-sub">
              {severityLabel(g.severity)} <span className="muted">({g.items.length})</span>
            </h3>
            <ul className="seo-issues">
              {g.items.map((i) => (
                <li key={i.id} className={`seo-issue seo-sev-${g.severity}`}>
                  <p>{i.message}</p>
                  {i.fix && <p className="muted seo-fix">How to fix: {i.fix}</p>}
                </li>
              ))}
            </ul>
          </div>
        ))
      )}
      {(view.suggestedTitle || view.suggestedDescription) && (
        <>
          <h3 className="panel-sub">Suggested search listing</h3>
          <p className="muted seo-source">{view.suggestionSource === "ai" ? "Written by the AI and checked for length by code." : "Made automatically from the page text."}</p>
          <div className="serp">
            {view.suggestedTitle && <p className="serp-title">{view.suggestedTitle}</p>}
            {view.suggestedDescription && <p className="serp-desc">{view.suggestedDescription}</p>}
          </div>
          <p className="muted seo-lengths">
            {view.suggestedTitle && <>Title: {lengthNote(view.suggestedTitle, 30, 60)}. </>}
            {view.suggestedDescription && <>Description: {lengthNote(view.suggestedDescription, 70, 160)}.</>}
          </p>
        </>
      )}
      {view.suggestedKeywords.length > 0 && (
        <>
          <h3 className="panel-sub">Keywords</h3>
          <ul className="chips">
            {view.suggestedKeywords.map((k) => (
              <li key={k} className="chip">
                {k}
              </li>
            ))}
          </ul>
        </>
      )}
      {view.stats.length > 0 && (
        <dl className="facts seo-stats">
          {view.stats.map((s) => (
            <div key={s.label}>
              <dt>{s.label}</dt>
              <dd>{s.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </details>
  );
}

function CodeFile({ file }: { file: DevFile }) {
  const [copied, setCopied] = useState<"idle" | "done" | "failed">("idle");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(file.content);
      setCopied("done");
    } catch {
      setCopied("failed");
    }
    setTimeout(() => setCopied("idle"), 2000);
  };
  return (
    <details className="code-file">
      <summary>
        <span className="code-path">{file.path}</span>
        <span className={`code-status code-${file.status}`}>{statusLabel(file.status)}</span>
        <span className="muted code-lines">{lineLabel(file.content)}</span>
      </summary>
      {file.purpose && <p className="muted">{file.purpose}</p>}
      {file.errors.length > 0 && (
        <ul className="criteria code-errors">
          {file.errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      <div className="code-actions">
        <button type="button" className="button button-small" onClick={copy}>
          {copied === "done" ? "Copied" : copied === "failed" ? "Could not copy" : "Copy code"}
        </button>
        {toolLabel(file) && <span className="muted">{toolLabel(file)}</span>}
      </div>
      <pre className="code-block" tabIndex={0} aria-label={`Code of ${file.path}`}>
        <code>{file.content}</code>
      </pre>
    </details>
  );
}

function DeveloperOutput({ view }: { view: DevView }) {
  return (
    <details className="research developer" open>
      <summary>
        Code <span className={`qa-badge ${view.needsReview ? "qa-review" : "qa-pass"}`}>{summaryLine(view)}</span>
      </summary>
      <p className="trust-line">The code was only read and syntax-checked. It was never run. Test it yourself before you use it.</p>
      {view.needsReview && <p className="sample-banner">Some files have problems. Read them carefully before you use them.</p>}
      {view.problems.map((p) => (
        <p key={p} className="sample-banner">
          {p}
        </p>
      ))}
      {view.notes && <p className="research-summary">{view.notes}</p>}
      {view.files.map((f) => (
        <CodeFile key={f.path} file={f} />
      ))}
    </details>
  );
}
