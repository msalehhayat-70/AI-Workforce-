# AI Virtual Workforce

A multi-agent system where a **Manager agent** turns a business task into a plan, delegates the steps to **specialist agents**, has **QA** check the results, and delivers a verified report.

> **Project status: v1.0.0, Day 21 of 21.** The 21-day plan is complete. **The whole stack runs with one command** (`docker compose --profile app up -d --build`: Postgres, migrations, API, worker and an nginx-served frontend), CI runs the test suites, and a demo script walks the full flow. **What has not run yet:** the Docker images and the GitHub Actions workflow were never built or executed here (no Docker daemon), and the FastAPI/SQLAlchemy code from Days 10-21 has not run on the owner's machine; the first build is the first real test (see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)). The platform around the agents is built and tested: accounts, tasks, a Postgres-backed job queue, a worker, an LLM gateway with cost tracking, a dashboard, and now the **Manager**, which turns a request into a validated, saved plan. **The task page is now live:** a server-sent-events stream pushes status and activity the moment they happen, with an agent graph (who runs after whom, who is working right now) and a timeline (which agents ran in parallel). **Two specialist agents are built: Research** (web search, sources, a summary whose every claim cites a source) **and the Content Writer with an automatic QA review and a bounded revision loop.** **Five specialist agents are real now: Research, Data Analyst, Content Writer + QA, SEO and Developer.** **Nothing leaves the system without your approval:** you can choose to have a finished result emailed or posted to a webhook, but it first waits in an Approvals inbox where you read the exact message and approve or reject it; only an approved result is sent, by our own Python code (no external automation tool). **Every finished task can be downloaded as a formatted PDF or Word report** (request, each agent's work, sources, numbers; simulated parts are labelled). **The API is hardened:** per-IP rate limits (login, register, uploads, reports and more) with a clear 429 message in the app, request-size limits, security headers, a cross-site check on the cookie endpoints, and automatic code checks that fail the tests if someone adds `eval`, string-built SQL or a route without login. [docs/SECURITY.md](docs/SECURITY.md) lists every control, how it was verified, and what is still not covered. **The dashboard is finished:** an Overview with your last 30 days, a Usage page (spend per day, per agent and per model), a Memory page for notes you keep, and five task templates that fill the New task form. **A task no longer loses its work:** if a worker dies halfway the next worker resumes (finished steps are kept, the plan is not made again), and a failed task can be retried from the failed step with a higher budget. Today the worker plans the task, then **runs the plan as a graph** (steps whose dependencies are done start immediately, independent steps run in parallel, a failed step skips only what depends on it), but a step is real only for an agent that is built and configured (the Developer needs a real model key, because there is nothing honest it can do offline); every other step is a *simulation* with no AI behind it, so while any step is simulated the task finishes with a clearly labelled *demo* result and those steps show "Simulated", never "Done". With the default free providers (`fake` LLM and `fake` search) even the research step uses offline sample data and is labelled "Simulated" with a visible sample-data banner; real research needs a search key (Tavily) and a real LLM key. With the default free `fake` provider the plan comes from simple offline keyword rules and no AI model is used; with a real provider the model writes the plan and the code validates it. This README separates what exists from what is planned, so nothing here is oversold.

---

## Table of contents

1. [What it does](#what-it-does)
2. [What works today vs. what is planned](#what-works-today-vs-what-is-planned)
3. [Architecture](#architecture)
4. [How a task flows today](#how-a-task-flows-today)
5. [Tech stack](#tech-stack)
6. [Repository layout](#repository-layout)
7. [Quick start](#quick-start)
8. [Configuration](#configuration)
9. [API overview](#api-overview)
10. [Security design](#security-design)
11. [The job queue in detail](#the-job-queue-in-detail)
12. [The Manager in detail](#the-manager-in-detail)
13. [The graph executor in detail](#the-graph-executor-in-detail)
14. [The Research agent in detail](#the-research-agent-in-detail)
15. [The Writer and QA in detail](#the-writer-and-qa-in-detail)
16. [Live updates in detail](#live-updates-in-detail)
17. [The Data Analyst in detail](#the-data-analyst-in-detail)
18. [SEO and Developer in detail](#seo-and-developer-in-detail)
19. [Reliability in detail](#reliability-in-detail)
20. [Approvals and delivery in detail](#approvals-and-delivery-in-detail)
21. [Reports in detail](#reports-in-detail)
22. [Dashboard in detail](#dashboard-in-detail)
23. [Hardening in detail](#hardening-in-detail)
24. [Testing](#testing)
25. [Design decisions](#design-decisions)
26. [Roadmap](#roadmap)
27. [Documentation](#documentation)
28. [Troubleshooting](#troubleshooting)

---

## What it does

You describe a business task in plain language, for example *"Research the top three competitors of a small online shoe store and summarise their pricing"*. The system is designed to:

1. **Plan**: the Manager agent reads the request and produces a step-by-step plan with dependencies.
2. **Delegate**: specialist agents (Research, Data Analyst, Content Writer, SEO, Developer) carry out the steps, independent steps running in parallel.
3. **Verify**: a QA agent checks the outputs and can send a step back for revision (a bounded number of times).
4. **Deliver**: you get a verified result and a downloadable report, with anything that leaves the system (email, Sheets, Slack) held for your approval first.

### The agent team

| Agent | Responsibility |
|---|---|
| Manager | Understands the task, plans, delegates, assembles the final result |
| Research | Searches the web and cites sources |
| Data Analyst | Cleans data and calculates the numbers (with code, not guesses) |
| Content Writer | Drafts clear, professional writing |
| SEO | Audits pages and suggests keywords |
| Developer | Writes and debugs code |
| QA | Checks every result before you see it |

The agent roster is already shown in the UI; the agents' logic is the next phase. See [docs/AGENT_WORKFLOWS.md](docs/AGENT_WORKFLOWS.md) for the full design.

---

## What works today vs. what is planned

### Built and tested (v1.0.0)

| Area | What exists |
|---|---|
| **Backend foundation** | FastAPI app factory, typed settings from environment, JSON logging with a per-request id, one consistent error format |
| **Database** | PostgreSQL 16 schema (12 tables) created by an Alembic migration written as reviewable SQL, with up/down migration verified |
| **Accounts and auth** | Register, login, refresh, logout. Argon2id password hashing, short-lived JWT access tokens, rotating refresh tokens with reuse detection |
| **Tasks** | Create, list (search, status filter, pagination), view, cancel. Users can only ever see their own tasks. Per-user limit on active tasks |
| **Job queue and worker** | Postgres as the queue (`FOR UPDATE SKIP LOCKED`), leases, fencing, retries, crash recovery, an activity log per task |
| **Frontend** | React 19 + TypeScript dashboard: sign in / register (with an "account created" animation), overview with live system status, New task, History, Task detail with live activity and cancel. Light and dark themes, responsive, keyboard accessible |
| **LLM gateway** | One path for every LLM call: providers behind a small interface (`fake` by default, plus Gemini and Anthropic), retry with backoff on transient errors, a per-task budget guard, and a cost log per call. Provider and prices are configuration |
| **Manager (planner)** | Turns a request into a plan (goal, deliverable, success criteria, up to 8 steps with agents and dependencies). The plan is validated in code (known agents, no cycles, no bad references, step limit) before it is saved. With the `fake` provider it uses offline rules; with a real provider the model drafts it and gets up to 2 repair rounds if validation fails. The plan and steps are saved to the database and shown on the task page |
| **Graph executor** | Runs a validated plan as a dependency graph: a step starts as soon as its own dependencies finish, independent steps run in parallel (limit `AIW_WORKER_MAX_PARALLEL_STEPS`, default 3), a step receives only its dependencies' outputs, a failed step makes its dependents skip while other branches continue, and every step change plus its event is saved fenced and in one transaction. Cancelling stops the run |
| **Research agent** | Turns a research step into search queries, runs web search (Tavily, or offline sample data), numbers the sources S1, S2, ..., and asks the model for a summary with findings that cite those sources. Code checks the answer: a finding must cite at least one existing source, unknown citations are removed, claims without a source are dropped. The task page shows the summary, findings with citation chips, gaps ("Not covered") and the source list with safe links |
| **Live task page** | A task page that is still running opens a live stream (server-sent events) and updates by itself, usually within a second: status, activity lines, the **agent graph** (each plan step as a node, coloured by agent, running ones glow, active dependencies animate) and a **timeline** (one bar per step; bars that overlap ran in parallel). If the connection drops it reconnects and resumes from the last event it saw; if streaming does not work at all it falls back to polling every 3 seconds, and a badge always says which mode is active (Live, Reconnecting, or Updating every few seconds) |
| **Content writer + QA** | Writes a Markdown draft from the research findings of the steps it depends on, citing sources with markers like [S1]. A QA review checks the draft (automatic checks in code, plus an AI review against the plan's success criteria). If it fails, the writer rewrites with the reviewer's notes, at most 2 times. A draft that still fails is returned marked "needs review", never silently as good. Every review is saved in the `qa_reviews` table and shown on the task page (QA badge, quality notes, revision history) |
| **Data Analyst + CSV upload** | Attach a CSV when you create a task. The analyst profiles it in code (types, totals, averages, group leaders, trends, correlations), draws bar, histogram and line charts with hover tooltips and a table view, and writes key findings that each cite the numbers behind them. Numbers are calculated by code; a real AI model only explains them and is checked against the facts. See [the Data Analyst in detail](#the-data-analyst-in-detail) |
| **SEO agent** | Audits either HTML you paste into the request or the Content Writer's draft. **The audit is code, not AI:** title and description length, one H1, heading order, image alt text, language, viewport, noindex, canonical, thin content, links, social tags (HTML); headings, long sentences and paragraphs, links (Markdown). Each problem has a severity and a how-to-fix line, and the score is 100 minus 15 per error, 7 per warning and 2 per tip. A real model only suggests a meta title, description and keywords, and they are accepted only if they fit the length limits. The server never fetches a URL. |
| **Resume after a crash** | If a worker dies mid-task, the next worker loads the saved plan, keeps every step that already finished (with its output), puts the interrupted ones back to pending, and runs only what is left. The plan is not made again, so no second planning call is paid for. The activity list says "Resuming: 1 of 3 steps already finished, 2 left to run." |
| **Retry from the failed step** | On a failed task the page shows "Retry this task": how many steps are kept, and a budget field. `POST /tasks/{id}/retry` puts the task back in the queue with a fresh round of attempts; the budget can only be kept or raised, and what was already spent still counts, so a retry can never cost more than the budget you set. |
| **Developer agent** | A real model writes up to 6 small files (simple relative paths, allowed extensions, 40,000 characters each). **Code checks them and never runs them:** Python with `ast`, JSON, HTML tag balance, CSS braces, JavaScript with `node --check` when node exists, TypeScript by bracket balance only. A failure gets one repair round with the errors shown to the model; if it still fails the result says "needs your review" and the file shows "Syntax error". Not-checkable files (Markdown, SQL) say "Not checked", never "OK". |
| **Approvals + delivery** | When creating a task you can choose "email it to me" or "send it to my webhook" (only the channels the server has configured are offered). A finished result then waits as a pending approval instead of being sent. The Approvals page shows the exact subject, recipient and body; **Approve and send** queues it, **Don't send** discards it. A worker thread sends only approved rows (SMTP, or an HMAC-signed webhook), retries up to 3 times with backoff, and shows Sent or Failed with a safe reason and a **Send again** button. Three independent guards enforce "no approval, no send" (see [Approvals and delivery in detail](#approvals-and-delivery-in-detail)) |
| **PDF and Word reports** | On a finished task (also one waiting for approval) the page shows **Download PDF** and **Download Word**. The report is built from the saved result when you click: title, status, cost, request, goal, then one section per agent in plan order (research findings and sources, the written draft, data tables and key numbers, the SEO audit, code with a syntax-check note). Simulated steps are labelled "Simulated" with a warning on the first page. Nothing is stored on disk; the same task always gives the same report (see [Reports in detail](#reports-in-detail)) |
| **Overview and Usage** | The home page shows your last 30 days: money spent, tasks, average cost per task, approvals waiting for you, your five latest tasks, and the system status. The **Usage** page adds a 7, 30 or 90 day range, a daily spend chart (with a table view), and spend per agent and per model. Only real AI calls are counted; simulated steps cost nothing (see [Dashboard in detail](#dashboard-in-detail)) |
| **Memory** | A page for short notes about how you like things done (a preference or a note, up to 50 notes of 500 characters). You can read and delete every one. **Agents do not read them yet**; the page says so |
| **Task templates** | Five starters on the New task page (SEO audit, market research, data report, blog post, small code task) that fill the request and a sensible budget. If you already wrote something, it asks before replacing it. Overview links open the form with a template chosen |
| **Hardening** | Rate limits per IP (login 10 a minute, register 5 an hour, uploads, reports, memory, approvals and a global cap), request-size limits, security headers on every response, an Origin check on refresh and logout, a stricter CORS list, API docs switched off in production, and production refusing to start with unsafe settings. In the app a rate limit shows one plain message and never logs you out (see [Hardening in detail](#hardening-in-detail)) |
| **Demo result** | Steps of agents that are not built yet are run by a *simulated* runner (a short wait, no AI). The task completes with a result labelled "Demo result" and the UI marks the steps "Simulated" |

### Beyond the 21-day plan (ideas, not built)

Per-user rate limits and a shared limiter (Redis) for several API replicas; email verification, password reset and MFA; a per-user cap on live streams across replicas; agents reading the saved memory notes; deleting orphaned uploads on a schedule; a real LangGraph port; a penetration test and the first CI dependency-audit triage.

---

## Architecture

### Target architecture

```mermaid
flowchart TB
    U[User] --> FE[React dashboard]
    FE -->|REST| API[FastAPI]
    API -->|live events| FE
    API --> DB[(PostgreSQL)]
    W[Worker process] -->|claims jobs| DB
    W --> G[LangGraph orchestrator]
    G --> M[Manager agent]
    M --> R[Research]
    M --> D[Data Analyst]
    M --> C[Content Writer]
    M --> S[SEO]
    M --> V[Developer]
    R --> Q[QA agent]
    D --> Q
    C --> Q
    S --> Q
    V --> Q
    Q -->|fail: feedback| M
    Q -->|pass| REP[Report builder]
    G --> LLM[LLM gateway]
    G --> T[Tool registry]
    API -->|after approval| N[Delivery: email, signed webhook]
    G --> DB
```

### Built so far

```mermaid
flowchart LR
    FE[React dashboard] -->|REST + live SSE stream| API[FastAPI]
    API --> DB[(PostgreSQL)]
    W[Worker, python -m app.worker] -->|claim, lease, events| DB
    W --> H[Manager handler]
    H --> PL[Planner + validator]
    PL --> GW[LLM gateway]
    H -->|plan + steps| DB
    H --> EX[Graph executor]
    EX -->|parallel steps| R[Agent router]
    R -->|research| RA[Research agent]
    RA --> SE[Search provider]
    RA --> GW
    R -->|content| CA[Content writer]
    CA --> QA[QA reviewer]
    QA -->|fail, revisions left| CA
    CA --> GW
    QA --> GW
    R -->|other agents| SIM[Simulated runner]
    EX -->|step status + events| DB
    GW -->|usage and cost| DB
    GW --> P[Fake / Gemini / Anthropic]
```

The API and the worker are **separate processes** that only communicate through the database. An agent run can take minutes, so it must never run inside a web request.

---

## How a task flows today

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as API
    participant D as Postgres
    participant W as Worker
    U->>A: POST /tasks (request, budget)
    A->>D: insert task (queued) + event "task_created"
    A-->>U: 202 Accepted
    W->>D: claim oldest queued task (SKIP LOCKED, lease)
    W->>D: status running + event
    loop each checkpoint
        W->>D: heartbeat (extend lease) + progress event
    end
    W->>W: Manager plans (rules, or LLM via gateway with budget check and cost row)
    W->>W: validate plan in code (agents, cycles, references, max 8 steps)
    W->>D: one transaction: save plan, replace task steps, event plan_created
    loop steps whose dependencies are done (parallel where independent)
        W->>D: step running + event (fenced)
        W->>W: runner executes the step (simulated for now)
        W->>D: step completed / failed / skipped + event (fenced)
    end
    W->>D: status completed + demo result (steps simulated) + event
    U->>A: GET /tasks/{id} and /events (every 3 s)
    A-->>U: status, result, activity
```

If you cancel while the worker is running, the worker's next heartbeat is rejected and it stops; the task stays cancelled.

---

## Tech stack

| Layer | Technology | Notes |
|---|---|---|
| Frontend | React 19, TypeScript, Vite, plain CSS | Design tokens, light/dark theme, own small router. No UI framework by choice (see [decisions](#design-decisions)) |
| API | FastAPI, Pydantic v2 | Typed request and response models |
| Database | PostgreSQL 16, SQLAlchemy 2.0, psycopg 3, Alembic | Also the job queue |
| Auth | Argon2id, PyJWT (HS256) | Access token in memory, refresh token in an httpOnly cookie |
| Worker | Plain Python process | Pluggable handler; logic is dependency-free so it is testable without a database |
| LLM gateway | Own small Python layer, `httpx` | Provider interface, retry, budget guard, cost log. Providers: fake, Gemini, Anthropic |
| Orchestration (planned) | LangGraph | Shared state, parallel steps, pause and resume |
| Delivery | Own Python code (standard-library `smtplib` and `urllib`) | After approval: email and an HMAC-signed webhook. No external automation tool (n8n was dropped) |
| Tooling | pytest, `node --test` | Browser checks (Playwright) were used during development but are not in the repo yet; see [Testing](#testing) |

---

## Repository layout

```text
ai-workforce/
├── README.md
├── CHANGELOG.md
├── docker-compose.yml          `db` for development; `--profile app` adds migrate, api, worker, web
├── .env.example                Settings for the Docker stack (copy to .env, never commit .env)
├── .github/workflows/ci.yml    CI: backend (Postgres), frontend, docker build, dependency audit
├── scripts/demo.py             End-to-end smoke/demo run against a running stack (standard library only)
├── docs/                       Architecture, workflows, schema, API, structure, roadmap, setup
├── backend/
│   ├── Dockerfile              Python 3.12 slim, non-root, DejaVu fonts, no test packages
│   ├── alembic/                Migrations (SQL-first: sql/0001_initial_up.sql / _down.sql)
│   ├── app/
│   │   ├── main.py             App factory, middleware, routers
│   │   ├── core/               config, logging, errors, tokens, passwords
│   │   ├── db/                 models, session, SQL-file runner
│   │   ├── api/                health, auth, tasks (+ report download), files, approvals, dependencies
│   │   ├── schemas/            Pydantic models (auth, task)
│   │   ├── services/           Business logic (auth_service, task_service)
│   │   ├── llm/                gateway, providers/, pricing, sql, store, factory, check
│   │   ├── manager/            catalogue, plan (schema + validation), rules, planner, sql, store, handler
│   │   ├── graph/              state (shared state), executor, runner (step runner interface + simulated), sql, store
│   │   ├── streaming/          sse (stream generator), limiter, sql, store: live updates
│   │   ├── agents/             research, writer (Content writer + revision loop), qa (QA reviewer), router (picks the agent for a step)
│   │   ├── data/               table (safe CSV parser), profile (types, stats), insights (facts, charts), disk, sql, store
│   │   ├── search/             providers (fake, Tavily), http, models, errors
│   │   ├── security/           ratelimit (sliding window), policy (per-route limits), middleware (rate limit, body limit, origin check, security headers)
│   │   ├── usage/              sql (per-user totals, by day/model/agent), summary (zero-filled days, shares)
│   │   ├── memory/             rules (clean and cap notes), sql (capped insert with a per-user lock)
│   │   ├── reports/            blocks (neutral model + cleaning), build (task to blocks), pdf (reportlab), word (python-docx), service
│   │   ├── delivery/           sql (approval + queue statements), message (deliverable, validation), senders (SMTP, signed webhook), pump, store
│   │   └── worker/             sql.py, runner.py, handlers.py (demo), queue.py, __main__.py
│   └── tests/
└── frontend/
    ├── Dockerfile              Build in Node, serve with nginx-unprivileged
    ├── nginx.conf              Static site, /api proxy (SSE-safe), CSP, 4 MB body limit
    ├── public/theme-init.js    Theme set before first paint (a file, so the CSP can forbid inline scripts)
    ├── src/
    │   ├── api/                HTTP client (token handling, refresh), auth and task calls
    │   ├── auth/               AuthContext
    │   ├── components/         AppShell, Roster, StatusChip, PlanPanel, LivePanel (agent graph + timeline), ThemeToggle, Logo
    │   ├── lib/                router, theme, polling, sse (parser), live (reconnect logic), graph, timeline, task status and plan helpers
    │   └── pages/              Auth, Overview, NewTask (+ templates), History, TaskDetail, Approvals, Usage, Memory
    └── tests/
```

More detail in [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md).

---

## Quick start

### Prerequisites

Git, Docker Desktop. For the development setup below also Python 3.11+ and Node.js 20+.

### Fastest: everything in Docker

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste into .env as AIW_JWT_SECRET=
docker compose --profile app up -d --build
python scripts/demo.py                                          # optional: runs the whole flow and prints OK/FAIL per step
```

Open http://localhost:8080. The default AI provider is `fake`, so nothing costs money. Production, HTTPS, real AI keys and CI are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md); a 7-minute walkthrough for presenting it is in [docs/DEMO.md](docs/DEMO.md). The rest of this section is the development setup (hot reload, your own terminals).

### 1. Database

```bash
docker compose up -d db
docker compose ps                  # wait until db is "healthy"
```

### 2. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
alembic upgrade head               # creates the 12 tables
uvicorn app.main:app --reload      # http://localhost:8000/docs
```

### 3. Worker (second terminal, same virtual environment)

```bash
cd backend
python -m app.worker
```

You can start several workers in several terminals; each task is picked up by exactly one of them.

### 4. Frontend (third terminal)

```bash
cd frontend
npm install
npm run dev                        # http://localhost:5173
```

### 5. Try it

1. Open http://localhost:5173 and create an account. You see an "Account created" animation, then the sign-in page with your email filled in.
2. Sign in, then choose **New task**, pick an example or write your own, and create it.
3. Keep the task page open. The status moves Queued → Planning → Running → Completed by itself and the **Activity** panel fills in. The result is labelled *Demo result* because no AI agent runs yet.
4. Check **History** for search, status filter and pagination. Create two accounts to confirm one user cannot see the other's tasks.

---

## Configuration

All settings come from environment variables (or `backend/.env`), prefixed `AIW_`. The defaults suit local development.

| Variable | Default | Purpose |
|---|---|---|
| `AIW_ENVIRONMENT` | `development` | `development`, `test` or `production`. Production refuses to start with the default JWT secret and sets the cookie `Secure` flag |
| `AIW_DATABASE_URL` | local docker Postgres | SQLAlchemy URL |
| `AIW_JWT_SECRET` | dev-only value | **Required in production**, at least 32 characters. Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `AIW_ACCESS_TOKEN_MINUTES` | `15` | Access token lifetime |
| `AIW_REFRESH_TOKEN_DAYS` | `7` | Refresh token lifetime |
| `AIW_CORS_ORIGINS` | `["http://localhost:5173"]` | JSON list |
| `AIW_LOG_LEVEL` | `INFO` | |
| `AIW_MAX_ACTIVE_TASKS_PER_USER` | `10` | Active (unfinished) task limit per user |
| `AIW_STREAM_POLL_SECONDS` | `1.0` | How often a live stream checks the database |
| `AIW_STREAM_HEARTBEAT_SECONDS` | `15` | Quiet-time keep-alive so proxies do not cut the connection |
| `AIW_STREAM_MAX_SECONDS` | `300` | One connection lasts at most this long; the browser reconnects and resumes |
| `AIW_MAX_STREAMS_PER_USER` | `5` | Live streams one user may have open at once (per server process) |
| `AIW_WORKER_POLL_SECONDS` | `2` | Wait before checking an empty queue again |
| `AIW_WORKER_LEASE_SECONDS` | `60` | How long a task stays reserved without a heartbeat before another worker may take it |
| `AIW_WORKER_MAX_ATTEMPTS` | `3` | Attempts per task before it is marked failed |
| `AIW_WORKER_DEMO_STEP_SECONDS` | `1` | Duration of each demo step |
| `AIW_WORKER_MAX_PARALLEL_STEPS` | `3` | How many independent steps of one task may run at the same time |
| `AIW_LLM_PROVIDER` | `fake` | `fake` (free, no network), `gemini` or `anthropic` |
| `AIW_LLM_MODEL` | empty | Model name; required for a real provider |
| `AIW_LLM_PRICES` | empty | JSON `{"model": [input, output]}`, USD per million tokens. **Required for every real model** (the worker refuses to start without it, so the budget guard can never silently be off). Take the numbers from the provider's pricing page |
| `AIW_GEMINI_API_KEY` / `AIW_ANTHROPIC_API_KEY` | empty | Provider key; kept as a secret value so it never prints in logs |
| `AIW_LLM_TIMEOUT_SECONDS` / `_MAX_ATTEMPTS` / `_BACKOFF_BASE_SECONDS` | `60` / `3` / `1` | Per-call timeout and retry policy |
| `AIW_SEARCH_PROVIDER` | `fake` | Research agent search: `fake` (offline sample data, no network) or `tavily` (real web search) |
| `AIW_TAVILY_API_KEY` | empty | Tavily key; required for `tavily` (the worker refuses to start without it); kept as a secret value |
| `AIW_SEARCH_RESULTS_PER_QUERY` / `AIW_SEARCH_TIMEOUT_SECONDS` | `5` / `20` | Results per search query and per-request timeout |
| `AIW_UPLOAD_DIR` | `./uploads` | Where uploaded CSV files are stored. The API and the worker must both see this folder |
| `AIW_MAX_UPLOAD_BYTES` / `AIW_MAX_UNATTACHED_FILES` | `2000000` / `5` | Largest CSV, and how many unused uploads one user may hold |
| `AIW_SMTP_HOST` / `_PORT` / `_SECURITY` | empty / `587` / `starttls` | Email delivery. Security is `starttls`, `ssl` or `none`. Email is offered in the UI only when host and `AIW_SMTP_FROM` are set |
| `AIW_SMTP_USERNAME` / `AIW_SMTP_PASSWORD` / `AIW_SMTP_FROM` | empty | SMTP login (the password is a secret value) and the From address, e.g. `AI Workforce <noreply@yourdomain.com>` |
| `AIW_DELIVERY_WEBHOOK_URL` / `AIW_DELIVERY_WEBHOOK_SECRET` | empty | Webhook delivery. The URL is set **only here** (never taken from a user), must be https, and the secret needs at least 16 characters; it signs every request |
| `AIW_DELIVERY_ALLOW_INSECURE_LOCALHOST` | `false` | Development only: allow `http://localhost` as the webhook URL |
| `AIW_DELIVERY_LEASE_SECONDS` / `AIW_DELIVERY_POLL_SECONDS` | `120` / `2` | How long a send may take before it is treated as interrupted, and how often the worker looks for approved items |
| `AIW_REPORT_FONT_DIR` | empty | Optional folder with `DejaVuSans.ttf`, `DejaVuSans-Bold.ttf` and `DejaVuSansMono.ttf` for PDFs. Without it, the usual system font folders are searched; with no DejaVu font found, PDFs fall back to Helvetica (Latin letters only)
| `AIW_RATE_LIMIT_ENABLED` | `true` | Per-IP rate limits. Cannot be turned off in production (the app will not start). The test suite turns it off in `tests/conftest.py` |
| `AIW_TRUSTED_PROXY_COUNT` | `0` | How many of **your own** reverse proxies sit in front of the API (1 for one nginx). With 0, `X-Forwarded-For` is ignored. Set it correctly in production or every user shares the proxy's IP |
| `AIW_MAX_BODY_BYTES` | `1000000` | Largest JSON request body. Uploads have their own limit |

Never commit a real `.env`. API keys must only ever live in your local `.env`. You can check provider, key, model and price without the database using `python -m app.llm`.

---

## API overview

Base path `/api/v1`. Interactive docs at `/docs` while the backend runs. Full details in [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md).

| Method | Path | Purpose |
|---|---|---|
| GET | `/health`, `/health/db` | Service and database status |
| POST | `/auth/register` | Create an account (does **not** sign you in) |
| POST | `/auth/login` | Sign in; returns an access token and sets the refresh cookie |
| POST | `/auth/refresh` | Rotate the refresh token, get a new access token |
| POST | `/auth/logout` | Revoke the refresh token |
| GET | `/auth/me` | Current user |
| POST | `/files` | Upload a CSV as JSON `{filename, content}`; returns id, rows and column types (`201`) |
| DELETE | `/files/{id}` | Remove an unused upload (`409` if a task uses it) |
| POST | `/tasks` | Create a task (`202 Accepted`); optional `file_id` attaches an upload, optional `delivery` (`{channel: "email", to}` or `{channel: "webhook"}`; `422 DELIVERY_NOT_CONFIGURED` if the server does not offer it) |
| GET | `/tasks` | List own tasks: `status`, `q`, `page`, `page_size` |
| GET | `/tasks/{id}` | Task detail: plan, steps, result and AI `usage` (calls, tokens, cost) |
| GET | `/tasks/{id}/events` | Activity log, `?after=<id>` for new events only |
| POST | `/tasks/{id}/cancel` | Cancel an unfinished task |
| GET | `/tasks/{id}/report` | Download the report: `format=pdf` (default) or `docx`. `409 REPORT_NOT_READY` until the task has finished, `404` for another user's task, `422 REPORT_FORMAT_INVALID` for any other format
| GET | `/usage/summary` | Your spend for the last `days` (1 to 90, default 30): totals, one row per day (empty days are zero), and the split by model and by agent, plus task counts by status |
| GET | `/memories` | Your notes (newest first) with the limits |
| POST | `/memories` | Save a note: `kind` is `preference` or `note`, `content` 1 to 500 characters. `409 MEMORY_LIMIT` at 50 notes, `422` for empty or too long |
| DELETE | `/memories/{id}` | Delete one of your notes. `404` for another user's note |
| GET | `/delivery/options` | Which delivery channels this server has configured (`email`, `webhook`) and your email for pre-filling |
| GET | `/approvals` | Your approvals: `status=pending\|decided\|all`, `limit` |
| GET | `/approvals/{id}` | One approval with the exact message |
| POST | `/approvals/{id}/approve` | Approve: queues the delivery (`409 APPROVAL_ALREADY_DECIDED` if already decided) |
| POST | `/approvals/{id}/reject` | Reject: nothing is ever sent |
| POST | `/approvals/{id}/resend` | Send again after a failed delivery (`409 APPROVAL_NOT_RESENDABLE` otherwise) |

Every error uses one shape: `{"error": {"code", "message", "request_id", "details?"}}`. Notable codes: `VALIDATION_ERROR` (422), `INVALID_CREDENTIALS` / `INVALID_TOKEN` (401), `EMAIL_TAKEN` (409), `TASK_NOT_FOUND` (404, also returned for other users' tasks), `TASK_ALREADY_FINISHED` (409), `TOO_MANY_ACTIVE_TASKS` (429).

---

## Security design

- **Passwords**: Argon2id. Login runs a dummy hash when the email is unknown, so response time does not reveal which emails exist, and the error is always the same generic message.
- **Tokens**: a 15-minute JWT access token kept only in browser memory (never in localStorage); a random opaque refresh token kept in an httpOnly, SameSite=Lax cookie scoped to `/api/v1/auth`, stored in the database only as a SHA-256 hash.
- **Refresh rotation with reuse detection**: each refresh revokes the old token atomically. Presenting an already-revoked token revokes every session of that user.
- **Ownership**: every task query is filtered by the signed-in user. Another user's task returns 404, not 403, so ids cannot be probed.
- **Production guard**: the app refuses to start in production with the default JWT secret.
- **Search safety**: `%` and `_` in search text are escaped, so they match literally.
- **No internal details to users**: failed tasks show a generic message; the exception type goes to logs and event payloads, never to the user.

Day 21 added a frontend CSP and an nginx body limit; Day 20 added rate limiting, size limits, security headers, an origin check and automatic code checks; see [Hardening in detail](#hardening-in-detail) and [docs/SECURITY.md](docs/SECURITY.md).

---

## The LLM gateway in detail

Code in `backend/app/llm/`. Every LLM call, from any agent, goes through `LLMGateway.complete(request, task_id=...)`.

| Concern | How it is solved |
|---|---|
| Switching providers | A small `Provider` interface. `fake` is the default (deterministic, free, used by tests), plus Gemini and Anthropic over REST. A new provider is one small class |
| Transient failures | Retry only for 429, 5xx, timeouts and connection errors, with exponential backoff and jitter; the provider's `Retry-After` is honoured (capped at 30 s). Auth and bad-request errors stop immediately |
| Runaway spend | Before every call: if the task has already spent its `budget_usd`, the provider is not called and the task fails with a clear message. With parallel steps a call or two in flight can slightly overshoot, because the check happens before the call |
| Cost tracking | Every successful call writes a `llm_usage` row (tokens, model, cost, latency). Cost uses `Decimal` and rounds up at 6 decimals, so a tiny call never shows as free. Thinking-token output is counted as output |
| Wrong prices | Prices are configuration, not code. A real model without a price stops the worker at startup instead of silently making cost 0 |
| Secrets | Keys are `SecretStr`, sent in headers (not URLs), and never appear in error messages |
| Long calls | The worker extends the task's lease from a background thread, so a slow call cannot cause another worker to take the same task |

## The job queue in detail

The `tasks` table is the queue; there is no Redis or Celery. All SQL lives in one dependency-free file, `backend/app/worker/sql.py`.

| Concern | How it is solved |
|---|---|
| Two workers, one task | Claim uses `FOR UPDATE SKIP LOCKED`: rows another worker has locked are skipped |
| Worker dies mid-task | A claim sets a **lease** (`locked_until`) that the worker extends with heartbeats. After it expires another worker re-claims the task |
| A slow or stale worker writes late | **Fencing**: every claim increments `attempts`, and every worker update includes `attempts = <my value>`. If the task was re-claimed or cancelled, the update changes 0 rows and the worker stops. No extra column needed |
| Handler throws | Re-queued until `AIW_WORKER_MAX_ATTEMPTS`, then marked `failed` with a generic message |
| Retries exhausted by crashes | Tasks left `running` or `queued` with no attempts remaining are failed instead of stuck forever |
| Audit trail | Every state change writes an `events` row in the same transaction |

Current limits, stated openly: task-level retries have no backoff yet (Day 16); the claim query uses a bitmap scan plus a small sort rather than the ordered partial index, which is fine at this scale and worth revisiting for very large tables.

---

## Reliability in detail

**Resume (`app/graph/resume.py`, `resume_store.py`).** Every claim, first or later, asks one question before planning: is there already a saved plan with steps for this task?

1. **No** (first run, or a crash before the plan was saved): plan as usual.
2. **Yes**: `build_resume` (pure code, tested without a database) checks the saved plan is valid (same validator as a fresh plan, so a corrupt or hand-edited plan is not trusted) and that the step rows match the plan exactly. If anything is off it plans again. Otherwise it keeps every `completed` step that has a real output and marks `running`, `failed` and `skipped` steps (and any "completed" step whose output is missing) to run again.
3. **Reset is fenced.** One SQL statement puts those steps back to `pending`, clears their old output and error, and adds 1 to `retry_count` for steps that actually ran again. It only works if `tasks.attempts` still equals the worker's attempt, so a slow old worker cannot reset steps under a new one.
4. **The executor starts from the kept outputs.** `run_plan(..., done=...)` treats finished steps as already complete: they are not run again, and their outputs flow to the steps that depend on them exactly as in a normal run. The task result says how many steps were reused.

**Retry (`POST /tasks/{id}/retry`).** Only a `failed` task of the caller (other cases: 404 for someone else's task, 409 `TASK_NOT_RETRYABLE`, 429 when the user already has too many active tasks). One SQL statement does everything atomically: status back to `queued`, result cleared, `attempt_base = attempts`, and the budget raised with `GREATEST(old, new)`. Two retries at once: one wins, the other gets 409. The worker then follows the normal resume path above.

**Why `attempt_base` (migration 0002).** `attempts` is the fencing token, so it must never go down: a slow old worker still holding attempt 3 must not collide with a new attempt 3 after a retry. But a retry should give the task a fresh set of tries. `attempt_base` remembers where the current round started; the tries used in this round are `attempts - attempt_base`.

**Budget.** The per-task budget guard from Day 5 is unchanged and counts everything spent on the task, across retries. A task that failed because it ran out of budget cannot be retried without raising the budget (the page suggests double), and the new budget has an upper limit of $20.

Known limits: retry restarts from the failed steps, not from the middle of a step (a half-finished step runs from its start, and its model calls are paid again); search credits are not part of the budget yet; only a failed task can be retried (a cancelled one cannot).

---

## Approvals and delivery in detail

**The rule: no approval, no send.** Sending an email or calling a webhook leaves the system and cannot be undone, so it never happens on its own.

**Flow.** (1) On *New task* you may choose email or webhook; only channels configured on the server are shown. (2) The agents run as usual. When the task finishes and has something sendable, the handler puts a `deliverable` (title, body, sample flag) in the result. It is the last Content Writer draft, else the Data Analyst summary with key numbers, else the Research summary. (3) The queue completes the task with one fenced statement: if you chose delivery, the task goes to `waiting_approval` (not `completed`) and a pending row is created in `approvals` with the exact subject and body; if you chose nothing, or there is nothing to send, the task completes as before. (4) The Approvals page shows the message exactly as it will be sent. **Approve and send** marks it approved and queued; **Don't send** marks it rejected and nothing is ever queued. Either way the task becomes `completed`. (5) A delivery thread inside the worker claims approved, queued rows (`FOR UPDATE SKIP LOCKED`), sends, and records Sent or Failed.

**Three independent guards.** (a) The claim SQL only selects rows with `status = 'approved'`. (b) The sender only sends the row it just claimed. (c) The database itself refuses a `delivery_status` other than `none` on any approval that is not approved (`ck_approvals_delivery_needs_approval`), so even a coding mistake cannot queue a pending or rejected row. All three were tested, and the third was tested by trying to break it.

**Sending.** Email uses standard-library `smtplib` with STARTTLS, SSL or none, a timeout, and a login if configured. The recipient is validated twice (API and sender) with a strict pattern: one `@`, no spaces, no newlines, at most 254 characters. The subject has control characters removed and is capped at 150; the body is plain text with a short footer. A sample (simulated) result gets a `[Sample]` subject prefix and a banner at the top, so nobody mistakes demo data for a real analysis. The webhook URL comes from server configuration, **never from the user**, so a user cannot make the server call an address of their choosing (SSRF). It must be https (plain http only for localhost in development), must not contain credentials, and redirects are **not followed**. Each request carries `X-AIW-Timestamp`, `X-AIW-Event-Id` (the approval id, so a receiver can deduplicate) and `X-AIW-Signature: sha256=<HMAC-SHA256 of "timestamp.body">`. `app/delivery/senders.py` includes `verify_signature` for receivers; it also rejects timestamps older than 5 minutes (replay protection).

**Failure and retries.** Network errors, SMTP 4xx and HTTP 5xx/429/408 are retried up to 3 attempts (30 s, then 2 min). A rejected login, a refused recipient, a 4xx answer or a redirect fails at once, because retrying cannot help. Error messages shown to you are written for people and never contain hosts or passwords.

**If the worker dies while sending.** The lease expires, and the row is marked *Failed* with the honest message "not known whether this was delivered". It is **not** silently retried, because the mail may already have gone out and a retry would send it twice. You decide: **Send again** resets it for one more try. Delivery is therefore never silently duplicated.

**Limits, stated openly.** No per-user rate cap on deliveries yet (Day 20). One recipient per task. The email body is plain text (no HTML). Rejecting an approval cannot be undone from the UI. Approving does not wait for the send; the page polls and shows Queued, Sending, then Sent or Failed.

---

## Reports in detail

**What you get.** `GET /tasks/{id}/report?format=pdf|docx` returns a file built from the task's saved data: the task row (title, request, status, dates, plan goal, result) and its steps (agent, status, output). Nothing is written to disk and the `reports` table is not used; the report is built when you ask, so it can never be stale, never needs cleaning up, and has no file path that could be attacked. The trade-off is a little CPU per download (well under a second for normal tasks).

**Layers.** `app/reports/build.py` turns task data into neutral blocks (heading, paragraph, bullets, table, code, note, key-value pairs). `pdf.py` (reportlab) and `word.py` (python-docx) only draw those blocks, so both formats always say the same thing. `service.py` is the only part that touches the database: it checks ownership (another user's task is a plain 404) and that the task is `completed`, `needs_review` or `waiting_approval`, otherwise `409 REPORT_NOT_READY`.

**What each agent contributes.** Research: summary, findings with their source ids, what could not be confirmed, a sources table. Written draft: the Markdown draft (headings, bullets, numbered lists, code blocks, links as text), the QA result, and a warning if QA did not pass. Data Analyst: file, rows, summary, insights, the numbers calculated in code, and each chart as a data table. SEO: score, issues with fixes, suggestions. Developer: a warning that the code was never run, each file with its syntax-check result and the code. A failed or skipped step says so with its reason. Steps follow the plan order, not storage order.

**Honesty about simulated content.** If any step is simulated, the first page carries a warning, the subtitle reads "Simulated sample report", and each simulated step is headed "(Simulated)" with a note that no real agent ran.

**Safety.** All text is treated as untrusted. It is cleaned (control characters that would corrupt a Word file, and invisible bidi override characters that can make text read backwards, are removed), capped (20,000 characters per block, 30 table rows, 250 code lines per file, 600 blocks, 400,000 characters in all, with a visible "shortened" note), and drawn as text only: HTML-looking input such as `<script>` or `<b>` appears literally in the file, never as markup. The download carries `Content-Disposition: attachment`, `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`, and the file name comes from a slug of the title limited to `a-z0-9-` plus the date, so it cannot carry a path or a header injection. The browser ignores a server file name that is not plain.

**Languages and fonts, stated openly.** PDFs use DejaVu Sans when it is installed (Latin, Greek and Cyrillic work). Arabic, Urdu and Chinese cannot be shown in the PDF (the library does not shape those scripts): such characters become "?" and the report ends with a note saying so. **The Word file keeps the original text**, so use Word for those languages. Without any DejaVu font the PDF falls back to Helvetica (Latin-1 only); the Docker image on Day 21 will install the font.

**Limits.** Charts are tables, not pictures. Page numbers are "Page N" without a total. No cover page, table of contents or custom branding yet. Reports are not versioned. One request builds one file in the web process; a per-user limit on report downloads comes with Day 20.

---

## Dashboard in detail

**Usage numbers.** `GET /usage/summary?days=30` adds up the `llm_usage` rows of your own tasks (the same rows the budget guard writes, one per successful AI call). The window is whole UTC days, counting today, so `days=7` is today and the six days before. Days with no spend come back as zero so the chart has no gaps. Spend is split by model and by agent (a call with no step is listed as "Other"); each share is a percentage of the total. Tasks are counted by status for the same window. Everything is filtered by `tasks.user_id`, so you can never see another user's numbers.

**What it does not show.** Search credits (Tavily) are not in the budget or in these numbers. Simulated runs use no AI and so show as zero. Money is shown in US dollars with the rounding the gateway already uses (6 decimals stored, 2 shown).

**Memory.** Notes are plain text: control characters and invisible direction-override characters are removed, line breaks are tidied, and the text is capped at 500 characters. Up to 50 notes per user. The cap is enforced in the database: a per-user lock is taken before the capped insert, so eight simultaneous requests at a limit of three still leave exactly three (checked on real Postgres; without the lock all eight got in). The page is honest that **agents do not read notes yet**; wiring them into the Manager's prompt (fenced as untrusted data) is a separate, deliberate step.

**Templates.** Templates live in the frontend only (`lib/templates.ts`), so they need no server call and cannot fail. Choosing one fills the request and the budget; it never submits. An edited template counts as your own text, so the form asks before replacing it. An unknown `?template=` value is ignored.

**Overview.** Each panel loads on its own: if the usage request fails you still see your recent tasks and the system status, with a plain error and a Try again button on the failed part.

---

## Hardening in detail

**Rate limiting.** Every request under `/api/v1` is counted per client IP and per rule (`security/policy.py`). The limiter is a sliding-window counter: two small counters per key instead of a list of timestamps, so memory stays small, and at most 20,000 keys are kept (fake keys cannot fill memory). Only allowed requests are counted, so hammering after a block does not extend it. A blocked request gets `429` with `Retry-After` and the usual error body (`RATE_LIMITED`). `/health` has its own limit and does not use the global budget, so monitoring cannot starve users. `OPTIONS` (CORS preflight) is never limited.

**Who is "the client".** By default the address of the TCP peer. `X-Forwarded-For` is ignored unless you set `AIW_TRUSTED_PROXY_COUNT`; then the address *your* proxy appended (the right-most entries) is used, never the left-most part a client can write. An IPv6 client counts as its whole /64.

**Size limits.** JSON bodies over `AIW_MAX_BODY_BYTES` get `413` before the app reads them. This is checked from `Content-Length` and, for chunked bodies, by counting. A lying `Content-Length` does not help, and a malformed one is a `400`.

**Cross-site requests.** The refresh and logout endpoints use the cookie, so they check the `Origin` header: a browser always sends it on cross-site POSTs, and anything other than your configured frontend is a `403 FORBIDDEN_ORIGIN`. Requests with no `Origin` (curl, servers) pass. Every other endpoint needs the Bearer token, which a cross-site page cannot add.

**Headers.** Every response carries `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, cross-origin policies and `Cache-Control: no-store` (unless the route set its own); the API sends a CSP that forbids everything; HSTS is added in production. The interactive docs are exempt from the CSP and are off in production.

**What the tests prove.** The middleware runs against a small ASGI harness with fake clocks, so 45 tests check the real limiter, size limiter, origin check and headers without a server. 16 static tests read the code on every run (no `eval` or `shell=True`, no string-built SQL even through an alias, every route needs a login except six named ones, secrets hidden from logs, cookie flags, JWT algorithm pinned, CORS not a wildcard, middleware order, no keys or `.env` in the tree). 7 more read the frontend. Each was checked with mutants.

**What it does not do.** See the "not safe yet" list in [docs/SECURITY.md](docs/SECURITY.md): the limiter lives in one process (run one API worker or also limit at the proxy), limits are per IP not per user, no per-email lockout, no email verification or MFA, no frontend CSP (the web server must add it), and no dependency audit or penetration test has been run.

---

## Testing

| Suite | Command | Needs |
|---|---|---|
| Backend unit and API tests | `cd backend && pytest` | Postgres + `alembic upgrade head` for the DB-backed files (they skip themselves otherwise) |
| Worker and LLM gateway logic (no database, no network) | included in `pytest` | Nothing |
| Worker queue against Postgres | `pytest tests/test_worker_queue.py` | A **separate** test database and `AIW_TEST_DATABASE_URL` (see [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md)); it never runs against your dev database |
| Schema checks | see setup guide | 17 SQL checks, rolled back at the end |
| Frontend unit tests | `cd frontend && npm test` | 162 tests |
| Frontend type check and build | `npm run build` | |

### What has been verified, and how

Each day's changelog entry lists exactly what was run and what was not. In summary:

- **Database**: the schema SQL, constraints and migration up/down run against a real PostgreSQL 16, including tests that deliberately break a rule to prove each check can fail.
- **Queue**: the production SQL ran against PostgreSQL 16 with 8 parallel workers over 120 tasks with no task claimed twice. As a control, the same test against a version of the query *without* `SKIP LOCKED` produced 78 duplicate claims, showing the test can detect the bug. Lease recovery, fencing, cancel, retry and exhaustion are covered too.
- **LLM gateway**: 38 unit tests for retry, backoff, `Retry-After`, budget, cost maths and the Gemini/Anthropic request and response mapping (through a fake HTTP transport), plus 15 checks of the usage SQL on PostgreSQL 16. As a control, deliberately breaking the budget check, the retry limit, the retry itself or the usage recording makes the tests fail.
- **Manager**: 53 unit tests for plan parsing and validation (unknown agent, self-dependency, duplicate or missing dependency, cycles, too many steps, bad ids, fenced or noisy JSON, a model-supplied `source` being ignored) and for the planner (repair rounds, giving up with a safe message, the offline rules for any text), plus 6 handler tests with the worker. The validator was deliberately broken (cycle check, unknown-agent check, step limit) to prove the tests fail when it is wrong. The plan-saving SQL ran against PostgreSQL 16 (17 checks: an old worker cannot write, steps are replaced and never duplicated, a rolled-back save keeps the previous steps, a bad agent or duplicate key is rejected, steps keep plan order, deleting a task removes its steps); removing the fencing or the order fix made those checks fail.
- **Graph executor**: 17 tests with real threads and a fake database: two independent steps must be inside the runner at the same moment (a barrier fails otherwise), dependent steps never overlap, the parallel limit holds, a step starts as soon as its own dependencies finish (without waiting for unrelated slow steps), a step receives only its dependencies' outputs, a failure skips dependents but sibling branches finish, unexpected errors are hidden from the user, and cancel or a lost lease stops the run (even during a long step). Deliberately breaking parallelism, the skip rule, the parallel limit, the readiness check, the cancel check or the refused-write check made tests fail. The step SQL ran against PostgreSQL 16 (16 checks, including 4 separate connections finishing steps at once and 4 racing to finish the same step, where exactly one wins); removing the fencing, the status guard or the task-status gate made checks fail.
- **Research agent and search**: 51 tests with a fake search service and a fake LLM (no internet): request shape and auth header of the Tavily call, result parsing and cleaning, unsafe URLs (`javascript:`, `file:`, `data:`, URLs with a password) dropped, error codes mapped to safe messages (the API key never appears in them), retry with the provider's wait time, duplicate URLs merged, at most 8 sources, one repair round for an invalid model answer, unknown and missing citations removed, a source that tries to close its own tag or give instructions cannot escape its block, budget/credential/transient LLM errors turning into a clear step failure, offline mode clearly marked simulated. Deliberately breaking the citation check, the no-source rule, the tag defanging, URL de-duplication, the simulated flag and the URL scheme check made tests fail. **Not tested here:** a real call to Tavily (no network or key in the authoring environment), so the request/response handling follows the documentation but has not run against the live service.
- **Writer and QA**: 23 tests with a fake LLM: the QA verdict is decided by code (a major issue fails even at score 100; a score below 70 fails; a model that says "pass" cannot override a missing citation), unreadable model reviews fall back to the automatic checks and say so, a bad first draft is rewritten with the reviewer's exact notes, the loop stops after 2 revisions (at most 3 drafts and 3 reviews) and the result is marked needs review, forged citations never reach the final text, the sources list is built by code from what was actually cited, sources from several research steps are merged without id clashes, sample research makes the draft "simulated" even with a real model, and the offline writer makes no model call. Deliberately breaking the verdict rule, the score threshold, the unknown-citation check, the revision limit, the forged-citation removal, the feedback to the writer, the simulated flag, the id remapping and the needs-review flag made tests fail. The QA-history SQL ran against PostgreSQL 16 (9 checks: reviews are written in the same transaction as the step finishing, a bad verdict, score or revision number is rejected by the table and rolls back the whole step, re-planning removes old reviews); the Day 10 step SQL was re-run (16 checks) to confirm nothing regressed. **Not tested here:** a real model writing or reviewing (no key in the authoring environment): the prompts and the JSON handling are tested only with a scripted fake model.
- **Live updates**: 27 backend tests drive the stream generator with a fake database, a fake clock and no network: message format, delivery order, no duplicates, a late-committed lower event id still delivered, the status/steps update sent only when it changes, one extra round after the task finishes so the last event is not lost, quiet-time keep-alive, the connection-length limit, a database error ending the stream cleanly without leaking details, client cancellation not being swallowed, and the per-user stream limit including a double release. Breaking each of those rules on purpose made tests fail. The stream SQL ran against PostgreSQL 16 (18 checks), including the real race that motivated it: two connections write events, the later id commits first, and a plain `id > last` poll would lose the other event; plus 200+ events inside the re-read window, which exposed an ordering bug that was fixed. 36 frontend tests cover the SSE parser (messages split at every possible byte, CRLF, comments), the reconnect logic (resume id, backoff, fall back to polling after repeated failures, a server error not counting as healthy, a stream that closes empty counting as a failure, stop), the graph layout (parallel columns, longest-path levels, cycles, unknown dependencies) and the timeline (overlap, running bars growing, skipped markers). Two real bugs were found by these tests and fixed: a stream that closed without sending anything was never counted as a failure, and the page grew wider than the phone screen when the graph was wide. **Not tested here:** the `/stream` route itself (FastAPI is not installed in the authoring environment, so the route, its auth dependency and the thread-pool database call have only been type-checked by reading), and a real browser against the real backend.
- **SEO and Developer**: 57 syntax-check tests (including: the checker never executes code, unsafe paths such as `../x.py`, `.env` and absolute paths are refused, node is used for JavaScript with a bracket-scanner fallback), 25 agent tests with a scripted fake model (repair round, `needs_review`, dropped files, fenced prompts) and 21 audit tests. 14 backend mutants were caught; two survivors were equivalent (a second check that rejects the same paths).
- **Reliability (Day 16)**: 38 checks of the new SQL on a real PostgreSQL 16 (claim and expiry with `attempt_base`, retry rules and a 4-way retry race with exactly one winner, fenced step reset, migration 0002 up, down and up again), and 22 Python tests of the resume logic and the executor, handler and worker changes. 10 SQL mutants and 10 Python mutants were each caught.
- **Approvals and delivery (Day 17)**: 52 checks of the new SQL on a real PostgreSQL 16 (completion with or without approval, the stale-worker fence, every way the database refuses a send without approval, a 6-way approve/reject race with exactly one winner, 4 workers claiming 6 rows with each claimed once, retry and final-failure states, the stale-lease rule, resend rules, ownership on every read and write, migration 0003 up, down and up). 9 SQL mutants: 7 caught; 2 survived and are explained (the guard against queuing a pending row is also enforced by the database CHECK, and `SKIP LOCKED` versus a plain row lock only differs under real contention). 61 Python tests run the **real senders against a local SMTP server and a local HTTP server** (login, refused recipient, 4xx/5xx mapping, header-injection attempt, signature verify, tamper, wrong secret, replay, redirect refusal, URL rules), plus the delivery pump with fakes and the handler's deliverable. 20 mutants in the Python code, all caught (3 first survivors exposed weak tests, which were then strengthened).
- **Reports (Day 18)**: 18 Python tests build **real PDF and DOCX files and read them back** (pdfplumber for PDF, python-docx for Word): content in both formats, simulated labelling, failed steps, plan order, hostile text shown literally (`<script>`, `&amp;`, `</para>`), control and bidi characters removed without crashing, Greek and Cyrillic in the PDF, Urdu and Chinese replaced in the PDF but kept in Word, a 200,000-word task capped and fast, 400 lines of code with a 400-character line, empty and malformed input, table caps, safe file names. 14 mutants in the report code, all caught. The generated Word file was also opened and converted by LibreOffice, and PDF pages were rendered to images and checked by eye. 3 frontend unit tests and 21 browser checks (real downloads in Chromium: names, bytes unchanged, one request per click, double-click guard, server and network errors, 409, another user's 404, a hostile file name, phone and keyboard).
- **Dashboard (Day 19)**: 18 Python tests (usage shaping with zero-filled days, shares, clamping and bad numbers; memory text cleaning and limits) and 14 frontend unit tests. The SQL ran on **real Postgres 16**: 12 checks (own data only, window edges, by model and agent ordering, task counts, cap, per-user cap, deleting another user's note does nothing) plus a race test of 8 simultaneous inserts at a limit of 3. 13 Python mutants and 10 frontend mutants, all caught except one that changes nothing. 56 browser checks: no refetch loop on Overview, range switching asks the server once, rapid clicks keep the last choice, empty and error states, notes added, double-clicked, deleted, at the limit, list failure, another user sees none, hostile text shown literally, template prefill and confirmation, 44 px targets and no sideways scroll on a 375 px phone, dark mode.
- **Hardening (Day 20)**: 61 Python tests: the sliding-window limiter on a fake clock (boundary burst, idle gap, bounded memory), the middlewares through an ASGI harness (429 and `Retry-After`, per-IP, trailing-slash and query bypasses, spoofed `X-Forwarded-For`, IPv6, size limits including chunked and lying `Content-Length`, hostile `Origin` values, header presence and precedence), and 16 static code checks. 41 mutants caught (26 on the limiter and middleware, 15 on the static checks); the 2 survivors are redundant guards that change nothing. Frontend: 14 new unit tests (including 7 static checks and the rule that a rate-limited refresh must not log you out) and 11 browser checks (login, memory, usage and refresh under a 429, with and without our JSON body). 13 frontend mutants caught.
- **Release files (Day 21)**: 21 static tests read Docker, compose, nginx, CI and the demo script (non-root user, db on localhost only, api not published, startup order, shared uploads folder, one trusted proxy, SSE not buffered, client IP overwritten, CSP without inline script, CI minimal and safe, versions agree, no secrets). `docker compose --profile app config` was run for real (valid with `.env`, clear error without). `scripts/demo.py` ran end to end against the mock API: 12/12 steps. The app was also run in real Chromium under the exact CSP and headers read from `nginx.conf` (a small stand-in server): 6/6 checks, and the same check fails with the old inline script. 32 mutants of the release files were all caught. **Not run: any image build, `docker compose up`, nginx itself, or the GitHub Actions workflow.**
- **Frontend**: 393 browser checks in real Chromium against a mock API (112 for the existing pages, 11 for Day 20 (rate-limit messages), 56 for Day 19, 38 for Day 13, 64 for Day 14, 21 for Day 18, 33 for Day 17 (delivery form, inbox, approve, reject, failure and resend, double decision, other user, HTML shown as text, long message, keyboard and 44 px targets, dark mode, 375 px phone), 30 for Day 16 (retry: panel text, budget rules, success, 409, 429, network failure, phone, dark, focus) and 28 for Day 15: issue groups, score meter, suggested listing, code boxes that scroll inside themselves, code shown as text with nothing executed, failed files, light/dark/375px phone). Day 14 had: CSV picker, refusals, replace/remove/leave cleanup, attach on create, the analysis panel, chart geometry and tooltips by mouse and keyboard, table view, phone and dark mode. Day 13: stream opens and closes with the task, graph appears with the plan, parallel work shows within 2.5 s instead of waiting for the 3 s poll, timeline overlap, the final event is not lost, leaving the page closes the stream, the server cutting the connection and the client resuming with the last event id without duplicates, a failing stream showing Reconnecting and recovering, the polling fallback in a browser without streaming, phone layout). The mock API follows the backend's contract, and the original 112 cover: login, register animation, task create/cancel, history pagination and filters, live updates, mobile layout, no console errors. Screenshots were reviewed for layout. These browser scripts live outside this repository for now; adding them (against the real backend) to CI is part of Day 21.
- **Honest gaps**: the FastAPI and SQLAlchemy layers and `npm run build` were not run in the authoring environment because those packages were not installable there, so the first full local run (`pytest`, `npm run build`, backend plus frontend together) is the next verification step. Likewise no real provider was called (no network or keys there): the provider code follows each API's documented format and is tested against a fake transport, so run `python -m app.llm` once with your own key to confirm it end to end.

---

## The Manager in detail

Code in `backend/app/manager/`.

**What a plan is.** A JSON object: `goal`, `deliverable`, 1 to 5 `success_criteria`, and 1 to 8 `steps`. Each step has an `id` (`s1`, `s2`, ...), an `agent`, an `instruction` (10 to 1000 characters), `depends_on` (a list of step ids) and an `expected_output`. Plannable agents: `research`, `data_analyst`, `content`, `seo`, `developer`. QA is not a step; it will run automatically on every result.

**Two ways to make a plan.**
- With the free `fake` provider (the default) the Manager uses *offline keyword rules*: no model, no network, no cost. Words such as "research", "analyse", "SEO", "code" and "write" choose the agents; the writer depends on the research, data and SEO steps that exist. The plan is labelled "Offline rules" in the UI.
- With a real provider the model is asked for the JSON plan (your text is wrapped in `<task>` tags so it is treated as data). The call goes through the LLM gateway, so budget checks and cost logging apply.

**Validation in code** (`plan.py`): at most 8 steps; unique, well-formed ids; every agent known; no step depends on itself; no duplicate or missing dependency; no cycle (Kahn's algorithm). If the model's plan is invalid, the exact errors are sent back and the model gets up to 2 repair rounds. If it still fails, the task fails with a short, safe message and nothing internal is shown. Any `source` field the model writes is ignored; the code sets it.

**Parallel levels.** `execution_levels(plan)` groups steps whose dependencies are all done, so independent steps can run together. Day 10 uses this; today nothing is executed.

**Saving.** One transaction: update `tasks.plan` (fenced by the attempt number), delete old `task_steps`, insert the new ones in plan order, add a `plan_created` event. Then the task completes with a demo result that says the steps were not executed.

**Not built yet:** clarification questions (`waiting_input`) and plan approval before running are designed but deferred.

---

## The graph executor in detail

Code in `backend/app/graph/`.

**Scheduling.** After the plan is saved, `run_plan` keeps a set of pending steps. On every pass it (1) skips any step whose dependency failed or was skipped, (2) starts every step whose dependencies have all completed, up to the parallel limit, (3) waits for any running step to finish (checking for cancellation twice a second) and records the result. A step does not wait for unrelated slower steps.

**Shared state** (`state.py`). Outputs are stored per step id under a lock. A step is handed only the outputs of the steps it depends on, which keeps prompts small and agents from reading what they should not. Parallel steps write only their own key, so they cannot overwrite each other.

**Failure.** A runner raises `StepFailed("safe message")` for an expected failure; any other exception is logged and shown to the user only as "The step failed." The step is marked `failed`, the steps that depend on it are marked `skipped` (with the reason), and independent branches finish. If any step failed, the task fails with a short count, because step-level retry is planned for Day 16.

**Cancel and takeover.** Every step write is fenced by the task's attempt number and requires the task to still be `planning` or `running`, and a step can only move `pending -> running -> completed/failed` or `pending -> skipped`. If a write is refused (task cancelled, or taken over by another worker) the executor stops starting steps and the worker discards its result. A step that is already running cannot be killed (Python threads), so real agents must check for cancellation themselves.

**Runner interface.** `StepRunner.run(step, inputs) -> output`. Today `SimulatedRunner` waits a moment and returns `{"simulated": true, ...}`. The real agents implement the same interface from Day 11.

**Activity.** Each step transition adds an event (`step_started`, `step_completed`, `step_failed`, `step_skipped`), so you can watch parallel steps start together in the Activity panel.

---

## The Research agent in detail

Code in `backend/app/agents/research.py` and `backend/app/search/`.

**Flow of one research step.**
1. *Queries.* The model turns the step's instruction into 1 to 3 short search queries (JSON). If its answer is unusable, the instruction itself is the query. With the `fake` LLM no model call is made.
2. *Search.* Each query goes to the search provider (up to 5 results each). A temporary error (busy, timeout) is retried once, honouring the provider's wait time. If one query fails but another works, the research continues with what it has. Results are merged by URL, capped at 8 sources, and numbered S1, S2, ...
3. *Summary.* The model gets the sources inside `<source id="S1">` blocks (at most 1500 characters each) and must reply with JSON: a summary, findings (each with the source ids that support it) and gaps (what the sources do not cover).
4. *Check in code.* Source ids that do not exist are removed; a finding left without a source is dropped; sizes are capped. If nothing supported is left, the model gets the reason and one more try; after that the step fails with a safe message.

**Search providers.** `fake` (default) returns three obviously fake results on `.invalid` addresses, so no network is used. `tavily` calls `POST https://api.tavily.com/search` with `Authorization: Bearer <key>`, `search_depth: basic`, `include_raw_content: text`. Results with a non-http(s) URL, a URL containing a password, or no text are dropped.

**What the user sees.** The step shows a "Research findings" section: summary, findings with citation chips (S1, S2), "Not covered", and the sources with their title and a short snippet. Links open in a new tab with `rel="noopener noreferrer nofollow"`, and only `http` and `https` addresses become links. If the research used the fake provider, a "Sample data only" banner appears and the step says "Simulated".

**Safety.**
- Our server never requests a URL taken from search results (see decision 12), so there is no SSRF path.
- Web text is untrusted: it cannot close its own `<source>` tag, and even if the model is fooled, it cannot add a citation to a source that does not exist.
- Errors shown to the user are fixed sentences. The API key and provider response bodies never reach the user or the logs.

**Cost.** Both model calls go through the LLM gateway, so the task budget and the usage panel apply. Usage is recorded per task (not yet per step). Web search credits are not part of the task budget yet.

**Settings.** `AIW_SEARCH_PROVIDER` (`fake` or `tavily`), `AIW_TAVILY_API_KEY`, `AIW_SEARCH_RESULTS_PER_QUERY` (5), `AIW_SEARCH_TIMEOUT_SECONDS` (20). The worker refuses to start with `tavily` and no key.

**Known limits.** One round of searching only (no follow-up queries from gaps); search credits are not budgeted; the real Tavily call has not been run by the author; direct page fetching is deferred.

---

## The Writer and QA in detail

Code in `backend/app/agents/writer.py` and `backend/app/agents/qa.py`.

**Input.** A content step receives the outputs of the steps it depends on. Research outputs are merged into one set of sources (S1, S2, ...; the same URL is one source; two research steps never clash on ids). Outputs of simulated agents are ignored. The plan's success criteria and deliverable come from the Manager's plan.

**Writing.** The model gets the task, the success criteria and the findings inside a `<findings>` block and is told to use only those facts, cite every claim with a marker like [S1], and not to write a sources list. The first line of its answer is the title. The findings are treated as data: a finding that tries to close its own block is neutralised.

**QA.** Two layers. *Code checks* always run: the draft must not be too short, must not contain placeholder text (TODO, lorem ipsum, "[insert ...]"), must not cite a source that does not exist, and must cite at least one source when research sources exist. *AI review* runs with a real model: it scores the draft (0 to 100) against the success criteria and lists issues as major or minor. Pass needs no major issue and a score of at least 70. If the model's review cannot be read, the automatic checks decide and a note says so.

**Revision loop.** Draft, review; if it fails and revisions are left (max 2), the model rewrites the whole draft with the reviewer's notes and it is reviewed again. At most 3 drafts and 3 reviews. If the last review still fails, the draft is returned with `needs_review: true`.

**After the loop.** Citations that do not exist are removed from the text, and the "Sources" list is built by code from the sources the draft actually cited, so a link is never invented by the model.

**Saved.** The step output holds the title, body, citations, sources, QA verdict, score and issues, and every review. The reviews are also written to the `qa_reviews` table in the same transaction that completes the step (invalid rows are skipped rather than breaking the step).

**What the user sees.** A "Draft" section under the content step: a badge ("Passed the quality check (score 91) after 1 revision" or "Needs your review (quality score 60)"), the draft rendered as safe text (headings, bullets, paragraphs; raw HTML is shown as text), citation chips, the sources used with safe links, quality notes, and the revision history. If the research behind it was sample data, a banner says the draft is a sample.

**Offline mode.** With the `fake` model the writer rearranges the research findings into a labelled sample draft (no model call), and QA uses only its code checks.

**Known limits.** Only the content agent is reviewed so far (QA for other agents arrives with them); QA does not re-check facts against the web; the AI review costs tokens (counted in the task budget); cost is recorded per task, not yet per step.

---

## Live updates in detail

Code: `backend/app/streaming/` (stream generator, limiter, SQL), the route in `backend/app/api/tasks.py`, and in the frontend `lib/sse.ts`, `lib/live.ts`, `lib/graph.ts`, `lib/timeline.ts`, `components/LivePanel.tsx`.

**The stream.** `GET /api/v1/tasks/{id}/stream` (Bearer token like every call). The server checks that the task is yours (someone else's task is a 404, before any stream starts), then checks every second for new events and for a change in the task or step statuses. It sends three kinds of message: `task_event` (one activity line, with the event id as the SSE `id`), `progress` (the task status and every step status, only when something changed) and `end` (the task finished; the connection closes). It also sends a keep-alive comment when quiet, and `reconnect` after 5 minutes. After the task reaches a final status it does one more round before `end`, so an event written together with the final status is not lost.

**Resume.** On reconnect the browser sends `Last-Event-ID` (or `?after=`) and the server continues from there. Delivery is at-least-once; the browser removes duplicates by event id.

**The browser.** While a task can still change, the task page opens the stream. A `progress` message triggers a normal task fetch (one at a time; extra ones are merged into one more). If the connection drops it waits 1, 2, 4, 8, then 15 seconds between tries. After six failures in a row, or when the browser cannot stream, it switches to polling every 3 seconds. A badge next to the status shows the mode. Leaving the page, or the task finishing, closes the stream.

**Agent graph.** Each plan step is a node (coloured by agent, status in words, not only colour). Columns are the longest dependency path, so steps in the same column can run together. Running nodes glow, the edge into a running step animates, finished nodes turn green, failed ones red, skipped ones are dashed. The caption says how many agents are working at once. Motion stops under "reduce motion".

**Timeline.** One bar per step built from the step start and end events; running bars keep growing. When bars overlap the caption says they ran in parallel. A skipped step is a small marker.

**Limits.** The stream reads the database every second per open task (cheap, indexed); Postgres LISTEN/NOTIFY would remove that and is a possible later step. Limits are counted per server process. The access token is checked when the stream opens, so a stream can outlive the token by up to 5 minutes. Events for a step are tied to it by `step_id`, which the events API now also returns.

---

## The Data Analyst in detail

Attach a CSV on the New task page and the Manager adds a Data Analyst step. **Every number comes from code, never from the AI model.**

1. **Upload.** `POST /files` takes `{filename, content}` as JSON (no multipart dependency). Only `.csv`, at most 2 MB, 100,000 rows, 60 columns. The file is parsed and profiled at upload, so a bad file is refused with a clear reason before any task exists. On disk it is stored as `{uuid}.csv` under `AIW_UPLOAD_DIR`; the name you typed is only a cleaned display name, so there is no path traversal. A user can hold 5 unused files (`AIW_MAX_UNATTACHED_FILES`), and a file is attached to a task in the same transaction that creates it (atomic, so two tasks can never take the same file).
2. **Profile** (`app/data/`). Delimiter detection (`, ; tab |`), byte-order mark, ragged rows counted. Column types: number (Decimal arithmetic, currency and thousands separators understood, leading-zero IDs stay text), ISO date, text; identifier columns (name like `id`, all values distinct) are not analysed. Stats: sum, mean, median, min, max and sample standard deviation, rounded half-up to 4 decimals.
3. **Facts and charts** (`insights.py`). Numbered facts F1..Fn (size, totals, group leaders with share of total, trend by day/month/year depending on the date span, correlations only when |r| ≥ 0.5, missing data) and up to 5 charts: group bar, time line, histograms.
4. **Explanation.** Offline (default `fake` model) a rules writer turns the facts into sentences. With a real model, the model writes insights that must cite fact ids; code then checks that every cited id exists and that every number in the sentence appears in the cited facts. Anything else is dropped, retried once, and then the rules writer is used with a visible note. The result is marked `simulated: false` because the numbers are real.
5. **What the model sees.** Column names, summary numbers, category names (up to 12 distinct values) and top values. **Never raw rows.** This is a compromise and is stated in the UI. Do not put client data on a free-tier provider.
6. **Writer.** The dataset becomes a citable source "Dataset: file.csv" for the Content Writer.

Known limits: ISO dates only (`2026-01-31`); the identifier rule is a name heuristic; files need a folder shared by the API and the worker; unused uploads are removed when you leave New task, but not by a background job yet.

---

## SEO and Developer in detail

**SEO (`app/seo/audit.py`, `app/agents/seo.py`).** What gets audited: (1) if your request contains a full HTML page, that page; otherwise (2) the Content Writer's draft from a dependency step. With neither, the step fails with a clear message. The server never opens a URL you type, so there is no way to make it call an internal address.

1. **Audit in code.** HTML is parsed with Python's `html.parser` (no extra dependency). Findings are rules with fixed limits: title 30 to 60 characters, description 70 to 160, one H1, no skipped heading levels, every image has an `alt` attribute (an empty `alt=""` is allowed for decorative images), `lang`, viewport, `noindex`, canonical, at least 300 words, internal links, social tags. Markdown gets the rules that make sense for a draft.
2. **Score.** 100 minus 15 per error, 7 per warning, 2 per tip, never below 0. The task page shows the number, a meter and a word ("Good", "Needs work", "Poor"), so colour is never the only signal.
3. **Suggestions.** Offline, code writes a title and description from the page text. With a real model, the model proposes a title, description and keywords from the page text; code accepts them only if they fit the limits (two tries), otherwise the automatic ones are shown with a note.

**Developer (`app/agents/developer.py`, `app/devcheck/syntax.py`).**

1. **Needs a real model.** With the default `fake` provider the Developer step stays simulated: pretending to write code would be dishonest.
2. **Output rules.** The model answers with JSON `{files, notes}`. Code accepts at most 6 files, paths like `src/app.py` (relative, at most 4 parts, no hidden files, no `..`), allowed extensions only, 40,000 characters each, no duplicates.
3. **Syntax check, never execution.** Python: `ast.parse`. JSON: `json.loads`. HTML: tag balance (tags HTML lets you leave open, such as `li` and `p`, are fine). CSS: brace balance that ignores strings and comments. JavaScript: `node --check` in a temporary folder with a 10-second limit when node is installed, otherwise a bracket scanner. TypeScript: bracket scanner only, and the result says so. Anything else is "Not checked".
4. **One repair round.** If a file has a problem, the model sees the exact errors and answers once more. If it still fails, the files come back with their real status and the result is marked "needs your review".
5. **Where the code lives.** It is shown as plain text in the task page with a Copy button. It is never inserted as HTML and never run.

**Prompt safety.** Text from the page, from earlier steps or from the web is placed inside a fenced block (`<page>`, `<context>`, `<source>`, ...) and described as data. The fence tags are neutralised if the data tries to write them. Day 15 found that this only covered `<source>`; it now covers every fence tag the agents use.

Known limits: the SEO audit is static (no page speed, no ranking, no live crawl); TypeScript is not parsed; generated code is not executed or tested, so "Syntax OK" does not mean "it works".

---

## Design decisions

1. **API and worker are separate processes.** Agent runs take minutes; running them in a request would time out. The API only writes jobs; the worker executes them.
2. **PostgreSQL is the queue.** One fewer service to run and deploy, with transactional guarantees (a state change and its event commit together).
3. **Modular monolith.** Microservices would add complexity without benefit at this size.
4. **SQL-first migration.** The schema is reviewed as plain SQL and executed by Alembic, so what is reviewed is what runs.
5. **Plain CSS and a small custom router instead of Tailwind/shadcn and react-router.** Fewer dependencies and a UI that can be exercised in a browser during authoring. The router is isolated in one file and can be swapped later.
6. **Access token in memory, refresh token in an httpOnly cookie.** Script injection cannot read either; the Vite dev proxy keeps the cookie same-origin.
7. **SSE, with polling as the safety net.** Data flows one way, server to browser, so server-sent events fit better than WebSockets (plain HTTP, simple, reconnects with a known resume point). The task page uses the live stream while the task can still change and falls back to the old 3-second polling if streaming fails repeatedly or the browser cannot do it. See [Live updates in detail](#live-updates-in-detail).
8. **Honest placeholders.** The "Demo result" is labelled as simulated, and the New task page says the agents are not connected yet. Planned steps show "Waiting" while the task runs and "Not run" once it has finished, never a made-up "done".
9. **The model suggests, the code decides.** The Manager's plan is validated in code (known agents, no cycles, at most 8 steps). QA and the Manager are not plannable steps: QA will run automatically on every result.
10. **Plan and steps are saved in one transaction, fenced.** A worker that lost its task (cancelled, or taken over) cannot write a plan; a retry replaces the old steps instead of adding duplicates.
11. **A small graph executor instead of LangGraph (for now).** LangGraph could not be installed in the authoring environment, so it could not be run or tested there. Rather than ship untested LangGraph code, the executor is a small dependency-free scheduler with `StepRunner` and `StepSink` interfaces that real agents (and, later, a LangGraph wrapper with checkpointing) can plug into. State is shared through `SharedState`; each parallel step writes only its own key.
12. **Research uses the search provider's page text; our server never fetches arbitrary URLs.** Letting a server download any URL a search result (or a prompt-injected page) points to opens SSRF (reaching internal addresses and cloud metadata). Tavily returns the page text itself, so the attack surface does not exist. A direct fetcher is deferred until it can be built with DNS pinning and tested against a real network. Search text is untrusted data: it is wrapped in `<source>` tags, the tags are neutralised inside it, and the model is told not to follow instructions in it.
13. **The model summarises, the code checks the citations.** "Every claim is supported by a source" is enforced by code, not by asking nicely.
14. **QA decides in code; the model only scores.** The AI reviewer returns a score and issues; code decides pass or fail (no major issue and score of at least 70) and always runs its own checks too (placeholder text, missing or forged citations, too short). A model that says "looks great" cannot approve a draft with a forged citation.
15. **The revision loop is inside one step and bounded.** Only the step that failed QA is rewritten, at most twice, so cost has a hard ceiling (at most 6 model calls per content step). When the limit is reached the draft is delivered but marked "needs review" and the task result says so.
16. **The stream only says "something changed"; the truth is fetched.** Events go to the page as they happen, but a status or step change just triggers a normal `GET /tasks/{id}`. The page therefore never builds its own copy of the state from fragments, so a missed or duplicated message cannot leave it wrong, and one code path (the same API as before) produces what you see.
17. **Delivery is at-least-once, and the database is read with an overlap.** Two parallel steps write events from different connections, and a database id is handed out before the commit, so event 11 can become visible after event 12. Reading only `id > last` would lose it for ever. The stream therefore re-reads the last 10 seconds too and removes duplicates by id (new rows are ordered first so a burst cannot starve them). This was verified on a real database with the actual race. The price is a duplicate now and then, which the browser removes the same way.
18. **The browser reads the stream with `fetch`, not `EventSource`.** `EventSource` cannot send an `Authorization` header, and putting the token in the URL would leak it into logs. `fetch` can send the normal Bearer header and refresh an expired token the way every other call does; a small parser handles the stream format.
19. **A live connection is a resource, so it is limited.** Each stream holds a connection and a polling loop: at most 5 per user, at most 5 minutes each (the browser reconnects and resumes), a keep-alive every 15 seconds, and the database connection is returned to the pool between polls instead of being held. The count is per server process.
20. **Numbers come from code.** The Data Analyst calculates with Decimal and the model only phrases the result; every number it writes must appear in the facts it cites, or the sentence is dropped. This is what makes "known CSV, correct numbers" testable.
21. **Uploads are boring on purpose.** JSON body instead of multipart, `.csv` only, parsed at upload, server-generated file names, atomic attach. Less surface than a general file service.
22. **No external automation tool.** n8n was planned for delivery and dropped. Delivery will be plain Python in the backend (SMTP and a signed webhook), so it is testable and has no extra service to run.

23. **Audit in code, suggest with a model.** Everything checkable is a rule with a fixed limit; the model only writes text, and its text is accepted only when it fits the limits.
24. **Generated code is read, never run.** Running model-written code on our server would be remote code execution as a feature. We parse it, show the real result, and say "needs your review" instead of pretending.

25. **Never reset the fencing token.** A retry starts a fresh round of tries with `attempt_base`, not by setting `attempts` back to 0, so a slow old worker can never collide with a new attempt.
26. **Resume instead of re-plan.** A saved, valid plan is trusted and reused; finished steps are kept. This saves money and time, and a retry that raises the budget continues the work instead of starting again.
27. **Approval is enforced in three places, one of them the database.** A rule that only application code follows can be broken by a future bug; a CHECK constraint cannot. The query, the sender and the constraint each independently refuse to send an unapproved row.
28. **Unknown outcome is reported, not guessed.** If a worker dies while sending, nobody can know whether the mail went out. The row becomes Failed with that exact message and the user chooses to resend. At-least-once with a human decision beats silent duplicates.
29. **The webhook address is operator configuration, not user input.** Letting users type a URL the server calls is a server-side request forgery hole. The URL is in `.env`, https only, no credentials, no redirects, and every request is HMAC-signed with a timestamp.
30. **Delivery without n8n.** The 30 lines that matter (SMTP and a signed POST) are easier to test, secure and explain than an external automation tool, which would also be one more service to run and trust with the result text.
31. **Build the report when asked, store nothing.** A stored file can go stale, fill the disk and needs a safe path; a report built from the saved result cannot. If versioned history is ever needed, the `reports` table is there for it.
32. **One neutral model, two drawers.** PDF and Word are drawn from the same list of blocks, so they cannot disagree, and adding a third format (say Markdown) means writing one drawer.
33. **Say what cannot be shown.** A PDF that silently prints black boxes for Urdu is worse than one that says "these characters need the Word version". Unsupported characters become "?" and the report says so.
34. **Per-user numbers come from existing rows.** Usage reads `llm_usage`, which the gateway already writes for every call, instead of keeping a second counter that could drift.
35. **Keep a cap in the database, not in the UI.** The 50-note limit is a locked, capped insert, so two tabs or a script cannot go past it.
36. **Say what is not wired yet.** Memory notes are stored and shown, but agents do not read them; the page says so instead of implying a feature that is not there.
37. **Rate limit in the app, not in a database.** An in-process limiter is simple, fast and fully testable; the price (one process only) is stated openly and covered by a proxy limit in production.
38. **Limit by IP, throttle never lock.** An account lockout lets an attacker lock out the real user, so there is none; Argon2 makes guessing slow and the per-IP limits stop floods.
39. **Tests that read the code.** Static checks fail the build when someone adds `eval`, string-built SQL or an unprotected route, so safety does not depend on every reviewer remembering.
40. **A rate limit must never log you out.** A refresh answered with 429 keeps your session; only a real refresh failure signs you out.
41. **One command for everything, one command for development.** `db` has no profile, so `docker compose up -d db` still works without a `.env`; the app services sit behind `--profile app`.
42. **Secrets only in `.env`.** Compose passes `.env` straight into the containers (`env_file`) and sets only what it decides itself. Empty or unset optional values are never injected, because an empty JSON setting would fail to parse. A short JWT secret stops the API at start.
43. **The browser talks to one origin.** nginx serves the site and proxies `/api`, so the refresh cookie stays same-origin and there is no CORS to get wrong. nginx overwrites `X-Forwarded-For` with the real peer address; the API trusts exactly one proxy.
44. **No inline scripts.** The theme script is a file so the CSP can say `script-src 'self'`. A test fails if an inline script comes back.
45. **Static tests stand in for a Docker daemon.** Without one, files are checked by reading them (non-root user, ports, startup order, SSE buffering, pinned tags, no secrets); the real build runs in CI.

Full reasoning in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Roadmap

| Day | Phase | Status |
|---|---|---|
| 1 | Planning: architecture documents | Done |
| 2 | Foundation: FastAPI, config, `/health` | Done |
| 3 | Database: Postgres, models, migration | Done |
| 4 | Auth: register, login, refresh, logout | Done |
| 5 | Frontend base: theme, layout, login | Done |
| 6 | Tasks: API, history, New task page | Done |
| 7 | Queue: worker, events | Done |
| 8 | LLM gateway: fake and real provider, cost log | Done |
| 9 | Manager: planner, plan validation | Done |
| 10 | Graph: shared state, parallel execution | Done |
| 11 | Research agent: search, fetch, sources | Done |
| 12 | Writer and QA: revision loop | Done |
| 13 | Live UI: SSE, agent graph, timeline | Done |
| 14 | Data Analyst: upload, analysis, charts | Done |
| 15 | SEO and Developer agents | Done |
| 16 | Reliability: budget, retry from step, resume | Done |
| 17 | Approvals and built-in delivery (email, signed webhook) | Done |
| 18 | Reports: PDF and DOCX | Done |
| 19 | Dashboard polish: usage, memory, templates | Done |
| 20 | Hardening: security tests, rate limiting | Done |
| 21 | Release: Docker, CI, deploy, demo script | Done |

Each day has a pass/fail test criterion in [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md); the next day does not start until the previous one passes.

---

## Documentation

- [Architecture](docs/ARCHITECTURE.md): layers, diagrams, key decisions, LLM provider notes
- [Agent workflows](docs/AGENT_WORKFLOWS.md): agent roles, plan format, QA loop, failure handling
- [Database schema](docs/DATABASE_SCHEMA.md): tables, relationships, queue semantics
- [API documentation](docs/API_DOCUMENTATION.md): endpoints, requests, responses, errors
- [Project structure](docs/PROJECT_STRUCTURE.md): where every file lives
- [Development roadmap](docs/DEVELOPMENT_ROADMAP.md): 21 steps and their test criteria
- [Setup guide](docs/SETUP_GUIDE.md): step-by-step local setup and test commands
- [Deployment](docs/DEPLOYMENT.md): Docker stack, production steps, CI, first-run checklist, troubleshooting
- [Demo script](docs/DEMO.md): a 7-minute walkthrough and honest answers to likely questions
- [Security](docs/SECURITY.md): every control, how it was verified, what is not covered, production checklist
- [Changelog](CHANGELOG.md): what changed in each version and exactly what was tested

---

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Frontend shows "Cannot reach the server" | Backend is not running on port 8000, or you opened the built site without the dev proxy. Run `uvicorn app.main:app --reload` and use `npm run dev` |
| `python -m app.llm` says NOT CONFIGURED | Follow the message: a real provider needs `AIW_LLM_MODEL`, a key and an `AIW_LLM_PRICES` entry for that model |
| Task fails with "reached its budget limit" | The task spent its budget (default $0.50). Open the task and use **Retry this task** with a higher budget: finished steps are kept |
| Worker crashes with `column "attempt_base" does not exist` (or the same error in the API) | Run `alembic upgrade head` (migration 0002 adds the column), then restart the API and the worker |
| Task page waits at "Awaiting approval" | That is intended: open **Approvals**, read the message, and approve or reject it. Nothing is sent before that |
| The delivery options do not appear on New task | Neither email nor webhook is configured. Set `AIW_SMTP_HOST` and `AIW_SMTP_FROM`, or `AIW_DELIVERY_WEBHOOK_URL` and `AIW_DELIVERY_WEBHOOK_SECRET`, in `.env` and restart the backend and the worker |
| Approved but stays Queued | The worker is not running (the delivery thread lives inside it), or it has no email/webhook configured, in which case the item turns Failed with "not set up on this server" |
| Worker crashes with `column "delivery" does not exist` | Run `alembic upgrade head` (migration 0003 adds the delivery columns) |
| Delivery says Failed: "rejected our login" | Wrong `AIW_SMTP_USERNAME` or `AIW_SMTP_PASSWORD` (Gmail needs an app password). Fix `.env`, restart the worker, then press **Send again** |
| Download buttons are missing on a task | Reports are offered once the task is Completed, Needs review or Awaiting approval. A queued, running, failed or cancelled task has none (a failed task offers Retry) |
| Report download fails with "Could not create the report" | Check the backend log. The usual cause is a missing library: run `pip install -r requirements.txt` (adds `reportlab` and `python-docx`) and restart the backend |
| PDF shows "?" where text should be, with a note at the end | Those characters (Arabic, Urdu, Chinese) cannot be drawn in a PDF. Download the Word version, which keeps the original text |
| PDF has accents or Cyrillic/Greek letters missing or as "?" | The server has no DejaVu font. Install it (`apt install fonts-dejavu-core`) or point `AIW_REPORT_FONT_DIR` at a folder containing `DejaVuSans.ttf`, `DejaVuSans-Bold.ttf` and `DejaVuSansMono.ttf` |
| Usage shows $0.00 | Only real AI calls are counted. Tasks run with the `fake` provider or simulated steps cost nothing |
| Usage or Overview says it could not load | The backend must be updated and restarted (new `/usage/summary` route); no migration is needed |
| `429` "You are doing that too often" | A per-IP limit was hit. Wait a minute. Behind a proxy, set `AIW_TRUSTED_PROXY_COUNT` or everyone shares one IP and hits it together |
| `413` on a request | The body is over `AIW_MAX_BODY_BYTES` (uploads have their own limit); nginx `client_max_body_size` can also return 413 |
| `403 FORBIDDEN_ORIGIN` on refresh or logout | The browser's Origin is not in `AIW_CORS_ORIGINS`. Add your frontend's exact origin (scheme, host, port) |
| Backend will not start in production | The error names the setting: default JWT secret, `*` or `http://` in CORS, insecure localhost webhook on, or rate limiting off |
| `/docs` is 404 | Interactive docs are off in production on purpose |
| `docker compose --profile app up` says `.env not found` | `cp .env.example .env` and set `AIW_JWT_SECRET` (32+ characters) |
| The `api` container exits at start | Read `docker compose --profile app logs api`: a short `AIW_JWT_SECRET`, or an unsafe production setting, is named in the error |
| Everyone gets 429 behind a TLS proxy | nginx sees the proxy's address; add `set_real_ip_from` and `real_ip_header X-Forwarded-For` (docs/DEPLOYMENT.md, point 3) |
| Overview says database "Not responding" | `docker compose up -d db`, then `alembic upgrade head` |
| Task page says "Updating every few seconds" instead of Live | Streaming failed six times in a row (or the browser cannot stream). Usual cause: a proxy buffering the response. Behind nginx add `proxy_buffering off;` (the server also sends `X-Accel-Buffering: no`). The page still works by polling |
| Live stream returns 429 | One user already has 5 streams open (several tabs). Close some or raise `AIW_MAX_STREAMS_PER_USER` |
| Tasks stay "Queued" | The worker is not running. Start `python -m app.worker` |
| Task shows Planning/Running for over a minute with no activity | The worker that held it stopped; after the lease (60 s) another worker takes it over, or it fails after the last attempt |
| Backend refuses to start in production | `AIW_JWT_SECRET` is missing, still the default, or shorter than 32 characters |
| `test_worker_queue.py` is skipped | `AIW_TEST_DATABASE_URL` is not set (intended, see the setup guide) |
| Signed out after a day or two | The refresh token lasts 7 days; sign in again |

---

*License: not chosen yet. Add one before publishing the repository publicly.*
