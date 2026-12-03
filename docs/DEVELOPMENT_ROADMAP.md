# Development Roadmap

Har "Day" ek chota kaam hai, calendar ki pabandi nahi. Test fail ho to agla day shuru nahi hoga.

| Day | Phase | Kya banega | Test criteria (pass hone ke liye) |
|---|---|---|---|
| 1 | Planning | Architecture documents | User approval |
| 2 | Foundation | Repo, FastAPI, config, /health | `/health` 200, pytest pass |
| 3 | Database | Docker Postgres, models, migration | Migration up/down chale |
| 4 | Auth | Register, login, refresh, logout | Ghalat password 401, revoked token fail |
| 5 | Frontend base | React app, theme, layout, login | Build pass, login flow chale |
| 6 | Tasks | Task API, history, New Task page | User dusre ka task na dekh sake |
| 7 | Queue | Worker, events | 2 workers ek job do baar na uthayen |
| 8 | LLM Gateway | Fake + real provider, cost log | Retry aur usage test |
| 9 | Manager | Planner, plan validation | Cycle/unknown agent reject |
| 10 | Graph | Shared state, parallel execution | Independent steps saath chalen |
| 11 | Research | Search, fetch, sources | Private IP block, sources saved |
| 12 | Writer + QA | Revision loop | Max 2 revisions ke baad needs_review |
| 13 | Live UI | SSE, agent graph, timeline | Refresh ke baad state sahi |
| 14 | Data Analyst | Upload, analysis, charts | Known CSV par sahi numbers |
| 15 | SEO + Developer | Do agents | Fixture page ke issues pakre; syntax check |
| 16 | Reliability | Budget, retry-from-step, resume | Worker band karke resume |
| 17 | Approvals + n8n | Inbox, webhook | Approval ke baghair kuch na jaye |
| 18 | Reports | PDF, DOCX | Dono files khulen, content sahi |
| 19 | Dashboard polish | Overview, usage, memory, templates | Mobile aur desktop check |
| 20 | Hardening | Security tests, rate limit | Security checklist pass |
| 21 | Release | Docker, CI, deploy, demo script | Saaf machine par guide se chale |

## Progress

| Day | Status |
|---|---|
| 1 | Documents delivered, approved ("continue") |
| 2 | Code likha gaya; **pytest abhi local par chalana baqi** |
| 3 | Schema SQL real Postgres 16 par test (up/checks/down/up: pass). SQLAlchemy models + `alembic upgrade/downgrade` + pytest local par chalana baqi |

## Har phase ke end par report

1. Kya implement hua
2. Kaunsi files bani ya badlin
3. Feature kaise kaam karta hai
4. Data flow
5. Test kaise karein, aur asal test result
6. Kya pending hai
