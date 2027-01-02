# Project Structure

Files phases ke saath banengi. Khali placeholder files nahi banayi jayengi.

```text
ai-workforce/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── worker.py
│   │   ├── core/        config.py, security.py, logging.py, errors.py
│   │   ├── db/          session.py, models.py
│   │   ├── schemas/     auth.py, task.py, agent.py
│   │   ├── api/         deps.py, auth.py, tasks.py, approvals.py, reports.py, usage.py, files.py, memories.py
│   │   ├── services/    task_service.py, event_service.py, approval_service.py, report_service.py
│   │   ├── orchestrator/ graph.py, state.py, planner.py, router.py
│   │   ├── agents/      base.py, research.py, data_analyst.py, content.py, seo.py, developer.py, qa.py
│   │   ├── llm/         gateway.py, providers.py, pricing.py, fake.py
│   │   └── tools/       registry.py, web_search.py, web_fetch.py, file_reader.py, data_ops.py, seo_audit.py, webhook.py
│   ├── alembic/
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   └── src/             main.tsx, App.tsx, api/, pages/, components/, hooks/, types/
├── (delivery code Day 17: backend/app/delivery/ email + signed webhook; koi n8n nahi)
├── docs/                project documents
├── docker-compose.yml        (Day 3: abhi sirf Postgres)
├── .env.example
├── .gitignore
└── README.md
```

Day 3 mein jo files add hui: `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial.py`, `backend/alembic/sql/0001_initial_up.sql` / `_down.sql`, `app/db/sqlfile.py`, `tests/schema_checks.sql`, `tests/test_sqlfile.py`, `tests/test_schema_parity.py`.

Day 13 mein add/badli: `app/streaming/{__init__,sse,limiter,sql,store}.py`, `app/api/tasks.py` (`/stream` route), `app/schemas/task.py` (`EventOut.step_id`), `app/core/config.py` (0.13.0, stream settings), `tests/test_streaming.py`; frontend: `src/api/{stream,client,tasks}.ts`, `src/lib/{sse,live,graph,timeline}.ts`, `src/components/LivePanel.tsx`, `src/pages/TaskDetailPage.tsx`, `src/styles.css`, `tests/{sse,live,graph}.test.ts`, `package.json`.
Day 14 mein add/badli: `app/data/{__init__,errors,table,profile,insights,disk,sql,store}.py`, `app/agents/{analyst,writer}.py`, `app/services/file_service.py`, `app/api/files.py`, `app/manager/{rules,planner,handler}.py`, `app/worker/__main__.py`, `app/schemas/task.py`, `app/core/config.py`. Frontend: `lib/{chart,analysis}.ts`, `api/files.ts`, `components/{Chart,PlanPanel}.tsx`, `pages/{NewTaskPage,TaskDetailPage}.tsx`.

Day 15 mein add/badli: `app/seo/{__init__,audit}.py`, `app/devcheck/{__init__,syntax}.py`, `app/agents/{seo,developer,research}.py` (`_defang` ab `FENCE_TAGS`), `app/worker/__main__.py`, `app/core/config.py` (version). Tests: `test_seo_audit`, `test_seo_agent`, `test_devcheck`, `test_developer_agent`, `test_research_agent`. Frontend: `lib/{seo,developer}.ts`, `components/PlanPanel.tsx`, `styles.css`, `package.json`, tests `seo.test.ts`, `developer.test.ts`.

Day 16 mein add/badli: `alembic/sql/0002_attempt_base_{up,down}.sql`, `alembic/versions/0002_attempt_base.py`, `app/graph/{resume,resume_store,sql,executor}.py`, `app/manager/handler.py`, `app/worker/{sql,runner,queue,__main__}.py`, `app/services/{task_sql,task_service}.py`, `app/api/tasks.py`, `app/schemas/task.py`, `app/core/config.py` (version). Tests: `test_resume`, `test_task_schemas`. Frontend: `lib/retry.ts`, `components/RetryPanel.tsx`, `api/tasks.ts`, `pages/TaskDetailPage.tsx`, `styles.css`, `package.json`, `tests/retry.test.ts`.

Day 17 mein add/badli: `alembic/sql/0003_delivery_{up,down}.sql`, `alembic/versions/0003_delivery.py`, `app/delivery/{sql,message,senders,pump,store}.py`, `app/api/approvals.py`, `app/schemas/approval.py`, `app/schemas/task.py` (`DeliverySpec`), `app/db/models.py`, `app/worker/{queue,__main__}.py`, `app/manager/handler.py`, `app/graph/{state,executor}.py`, `app/core/config.py`, `app/main.py`, `.env.example`. Frontend: `pages/ApprovalsPage.tsx`, `components/DeliverySection.tsx`, `lib/approvals.ts`, `api/approvals.ts`, `api/tasks.ts`, `pages/{NewTaskPage,TaskDetailPage}.tsx`, `App.tsx`, `AppShell.tsx`, `styles.css`.

Day 18 mein add/badli: `app/reports/{__init__,blocks,build,pdf,word,service}.py`, `app/api/tasks.py` (`GET /{id}/report`), `app/core/config.py` (version), `requirements.txt`, `tests/test_reports.py`. Frontend: `lib/report.ts`, `api/report.ts`, `components/ReportPanel.tsx`, `pages/TaskDetailPage.tsx`, `styles.css`, `tests/report.test.ts`, `package.json`.

Day 19 mein add/badli: `app/usage/{__init__,sql,summary}.py`, `app/memory/{__init__,rules,sql}.py`, `app/api/{usage,memories}.py`, `app/main.py`, `app/core/config.py` (version), `tests/test_usage_summary.py`, `tests/test_memory_rules.py`. Frontend: `lib/{usage,memory,templates}.ts`, `api/{usage,memory}.ts`, `components/UsageTiles.tsx`, `components/AppShell.tsx`, `pages/{Usage,Memory,Overview,NewTask}Page.tsx`, `App.tsx`, `styles.css`, `package.json`, `tests/{usage,memory,templates}.test.ts`.

Day 20 mein add/badli: `app/security/{__init__,ratelimit,policy,middleware}.py`, `app/main.py`, `app/core/config.py`, `.env.example`, `docs/SECURITY.md`, `tests/{conftest,asgi_harness,test_ratelimit,test_security_middleware,test_security_static}.py`. Frontend: `api/client.ts`, `lib/{errors,usage,memory,report,approvals,retry}.ts`, `pages/{AuthPage,NewTaskPage}.tsx`, `package.json`, `tests/{errors,security,client,retry}.test.ts`.

Day 21 mein add/badli: `docker-compose.yml`, `.env.example`, `.github/workflows/ci.yml`, `scripts/demo.py`, `docs/{DEPLOYMENT,DEMO}.md`, `backend/{Dockerfile,.dockerignore,requirements.txt,tests/test_release_static.py}`, `backend/app/core/config.py` (version). Frontend: `Dockerfile`, `.dockerignore`, `nginx.conf`, `index.html`, `public/theme-init.js`, `package.json`, `tests/security.test.ts`.

Day 12 mein add/badli: `app/agents/{writer,qa}.py`, `app/graph/{qa_rows,sql,store,state,executor}.py`, `app/manager/handler.py` (runner_factory(claim, plan), needs_review), `app/worker/__main__.py`, `app/core/config.py` (0.12.0), `tests/{test_writer_qa,test_manager_handler}.py`; frontend: `src/lib/content.ts`, `src/components/PlanPanel.tsx`, `src/styles.css`, `tests/content.test.ts`, `package.json`.

Day 11 mein add/badli: `app/search/{__init__,models,errors,http,providers}.py`, `app/agents/{__init__,research,router}.py`, `app/graph/{state,executor}.py` (simulated count), `app/manager/handler.py` (runner_factory, mila-jula result), `app/schemas/task.py` (StepOut output/error), `app/worker/__main__.py`, `app/core/config.py` (0.11.0, search settings), `.env.example`, `tests/{test_search,test_research_agent,test_manager_handler,test_task_schemas}.py`; frontend: `src/lib/research.ts`, `src/api/tasks.ts`, `src/components/PlanPanel.tsx`, `src/styles.css`, `tests/research.test.ts`, `package.json`.

Day 10 mein add/badli: `app/graph/{__init__,state,runner,executor,sql,store}.py`, `app/manager/handler.py` (plan chalana), `app/worker/__main__.py`, `app/core/config.py` (0.10.0, `worker_max_parallel_steps`), `.env.example`, `tests/{test_graph_executor,test_manager_handler}.py`; frontend: `src/lib/plan.ts` (Simulated label), `src/components/PlanPanel.tsx`, `src/styles.css`, `tests/plan.test.ts`, `package.json`.

Day 9 mein add/badli: `app/manager/{__init__,catalogue,plan,rules,planner,sql,store,handler}.py`, `app/worker/__main__.py` (Manager handler), `app/core/config.py` (version 0.9.0), `tests/{test_manager_plan,test_manager_planner,test_manager_handler}.py`; frontend: `src/lib/plan.ts`, `src/components/PlanPanel.tsx`, `src/pages/TaskDetailPage.tsx`, `src/styles.css`, `tests/plan.test.ts`, `package.json` (test script, 0.9.0).

Day 8 mein add/badli: `app/llm/{models,errors,pricing,gateway,sql,store,factory,check,__main__}.py`, `app/llm/providers/{base,http,fake,gemini,anthropic}.py`, `app/worker/{runner,handlers,__main__}.py` (PermanentFailure, background heartbeat, gateway), `app/core/config.py` (LLM settings), `app/schemas/task.py` + `app/services/task_service.py` + `app/api/tasks.py` (usage), `tests/{test_llm_gateway,test_llm_providers}.py` (+ badle: `test_worker_runner`, `test_task_schemas`, `test_tasks_api`, `test_config`), `.env.example`; frontend: `src/lib/taskStatus.ts` (formatCost), `src/pages/TaskDetailPage.tsx` (AI usage panel).

Day 7 mein add/badli: `app/worker/{sql,runner,handlers,queue,__main__}.py`, `app/core/config.py` (worker settings), `app/api/tasks.py` + `app/services/task_service.py` + `app/schemas/task.py` (events endpoint), `tests/{test_worker_runner,test_task_schemas,test_worker_queue}.py`; frontend: `src/lib/polling.ts`, `src/pages/TaskDetailPage.tsx` (Activity, Demo result), `src/api/tasks.ts`.

Day 6 mein add/badli: `app/schemas/task.py`, `app/services/task_service.py`, `app/api/tasks.py`, `tests/test_tasks_api.py`; frontend: `src/api/tasks.ts`, `src/lib/{taskStatus,flash}.ts`, `src/components/StatusChip.tsx`, `src/pages/{NewTaskPage,HistoryPage,TaskDetailPage}.tsx`, `tests/tasks.test.ts`. Register ab sirf account banata hai (`api/auth.py`).

Day 4 mein jo files add hui: `app/core/tokens.py`, `app/core/passwords.py`, `app/schemas/auth.py`, `app/services/auth_service.py`, `app/api/auth.py`, `app/api/deps.py`, `tests/test_tokens.py`, `tests/test_config.py`, `tests/test_auth_api.py`.

Day 5 mein `frontend/` bana:

```text
frontend/
├── package.json, tsconfig.json, vite.config.ts, index.html, .env.example
├── tests/client.test.ts
└── src/
    ├── main.tsx, App.tsx, styles.css, env.d.ts
    ├── api/        client.ts (token, refresh, errors), auth.ts, types.ts
    ├── auth/       AuthContext.tsx
    ├── lib/        router.tsx, theme.ts
    ├── data/       agents.ts
    ├── components/ AppShell, Roster, Logo, ThemeToggle
    └── pages/      AuthPage, OverviewPage
```

## Har important file mein kya hoga

| File | Content |
|---|---|
| main.py | FastAPI app, routers, CORS, error handlers |
| worker.py | Queue se job uthana, graph chalana, lease renew |
| config.py | `.env` se settings |
| security.py | Password hash, JWT |
| logging.py | Structured logs, request id |
| errors.py | Custom exceptions aur error format |
| session.py / models.py | DB connection (lazy engine, get_db dependency) / tables |
| sqlfile.py | Migration SQL ko statements mein todna |
| alembic/sql/*.sql | Asal schema (up/down) |
| schemas/*.py | Request, response aur agent output ke shapes |
| api/*.py | Sirf HTTP endpoints |
| deps.py | Current user, DB session |
| services/*.py | Business logic |
| graph.py | LangGraph nodes aur edges |
| state.py | Shared state definition |
| planner.py | Manager Agent aur plan validation |
| router.py | Ready steps dispatch (parallel) |
| agents/base.py | Common agent behaviour: prompt, schema, logging |
| agents/*.py | Har agent ka prompt, tools, output schema |
| gateway.py | LLM call, retry, usage record |
| providers.py | Gemini / Claude adapters |
| pricing.py | Model rates |
| fake.py | Test aur demo mode ka fake LLM |
| tools/registry.py | Kaunsa agent kaunsa tool use kar sakta hai |
| tools/*.py | Har tool ek file |
| docker-compose.yml | Postgres (baad mein poora stack) |
| .env.example | Zaroori variables, bina real keys |

## Frontend dashboard

| Page | Content |
|---|---|
| Login / Register | Auth |
| Overview | Active tasks, success rate, cost chart |
| New Task | Text box, templates, file upload, budget |
| Task Detail | Live agent graph, timeline, outputs, sources, QA scorecard, report download |
| History | Search aur filters |
| Approvals | Approve / reject with preview |
| Agents | Roles aur performance |
| Usage | Tokens aur cost per model/task |
| Settings | Profile, memory management |

Design direction: dark aur light theme, sidebar layout, har agent ka apna rang, mobile responsive, loading/empty/error states, keyboard accessible.
