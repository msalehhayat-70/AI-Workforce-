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
├── n8n/                 workflows (JSON)
├── docs/                project documents
├── docker-compose.yml        (Day 3: abhi sirf Postgres)
├── .env.example
├── .gitignore
└── README.md
```

Day 3 mein jo files add hui: `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial.py`, `backend/alembic/sql/0001_initial_up.sql` / `_down.sql`, `app/db/sqlfile.py`, `tests/schema_checks.sql`, `tests/test_sqlfile.py`, `tests/test_schema_parity.py`.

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
