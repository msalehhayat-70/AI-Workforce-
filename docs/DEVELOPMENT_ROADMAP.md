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
| 17 | Approvals + Delivery (code mein) | Inbox, email (SMTP), signed webhook | Approval ke baghair kuch na jaye |
| 18 | Reports | PDF, DOCX | Dono files khulen, content sahi |
| 19 | Dashboard polish | Overview, usage, memory, templates | Mobile aur desktop check |
| 20 | Hardening | Security tests, rate limit | Security checklist pass |
| 21 | Release: Dockerfiles (backend, frontend+nginx), compose (`--profile app`), `.env.example`, CI workflow, `scripts/demo.py`, `docs/DEPLOYMENT.md`, `docs/DEMO.md`, frontend CSP. 23 release static tests, `docker compose config` asli, demo 12/12 mock par. Image build, `compose up`, nginx aur CI ka pehla run yahan nahi hue |
| 21 | Release | Docker, CI, deploy, demo script | Saaf machine par guide se chale |

## Progress

| Day | Status |
|---|---|
| 1 | Documents delivered, approved ("continue") |
| 2 | Code likha gaya; **pytest abhi local par chalana baqi** |
| 3 | Schema SQL real Postgres 16 par test (up/checks/down/up: pass). SQLAlchemy models + `alembic upgrade/downgrade` + pytest local par chalana baqi |
| 4 | Auth code likha. Token tests + refresh-rotation SQL yahan test. API tests (`test_auth_api.py`) local par chalana baqi |
| 5 | Frontend base likha. 10 unit tests + 33 browser checks (mock API) yahan pass. `npm run build` aur asal backend ke saath chalana local par baqi |
| 6 | Task API + register fix + 3 pages likhe. 16 unit tests, 66 browser checks (mock API), asal Postgres par SQL logic yahan pass. `pytest` (FastAPI/SQLAlchemy), `npm run build` aur asal backend ke saath chalana local par baqi |
| 7 | Queue + worker + events API + Activity panel likhe. Asal Postgres 16 par 26 checks (8 parallel workers, 120 tasks, koi duplicate nahi; bina SKIP LOCKED wali query mein duplicates aaye), 22 Python tests (runner + schemas), 19 frontend tests, 75 browser checks yahan pass. `pytest` (FastAPI/SQLAlchemy), worker DB tests (alag test database), `npm run build` local par baqi |
| 8 | LLM gateway (fake + Gemini + Anthropic), retry/backoff, budget guard, cost log, background heartbeat, AI usage panel likhe. 72 Python tests (gateway: retry, backoff, Retry-After, budget, usage, cost math, provider request/response mapping; mutation checks), asal Postgres par usage SQL ke 15 checks, 21 frontend tests, 80 browser checks yahan pass. Asli provider ko call (`python -m app.llm`), `pytest` (FastAPI/SQLAlchemy), `npm run build` local par baqi |
| 9 | Manager (planner, validator, plan save) likha. 59 Manager tests + worker/LLM tests = 118 Python tests, asal Postgres par plan-save SQL ke 17 checks (fencing aur order fix hata kar test fail dekha), validator mutation checks, 30 frontend tests, 92 browser checks yahan pass. `pytest` poora (FastAPI/SQLAlchemy), `npm run build`, asli provider par plan, end to end local par baqi |
| 10 | Graph executor (shared state, parallel steps, failure skip, cancel) likha, LangGraph ke baghair (install nahi ho saka). 139 Python tests (asal threads par parallel proof, mutation checks), asal Postgres par step SQL ke 16 checks (4 parallel connections, racing finish, fencing/guard hata kar test fail dekha), 31 frontend tests, 94 browser checks yahan pass. `pytest` poora (FastAPI/SQLAlchemy), `npm run build`, end to end local par baqi |
| 11 | Research agent (search, sources, citation check) likha. Asli Tavily call yahan chala nahi (network/key nahi); baqi sab nakli search/LLM ke saath: 193 Python tests (mutation checks), 35 frontend tests, 103 browser checks pass. Direct URL fetch jaan boojh kar nahi banaya (SSRF). `pytest` poora, `npm run build`, asli Tavily + LLM par ek task local par baqi |
| 12 | Content writer + QA + revision loop likha. 216 Python tests (nakli model, mutation checks), asal Postgres par QA-history SQL ke 9 checks, 41 frontend tests, 112 browser checks yahan pass. Asli model ka likhna/review karna aur asli Tavily abhi live nahi chale (key nahi). `pytest` poora, `npm run build`, asli keys ke saath ek task local par baqi |
| 13 | Live UI: SSE stream (`GET /tasks/{id}/stream`), agent graph, timeline, reconnect/resume, polling fallback. 243 Python tests, 77 frontend tests, 150 browser checks (mock API), asal Postgres par stream SQL ke 18 checks (late-commit race ka saboot) yahan pass; 2 asal bugs mile aur theek hue. `/stream` route khud (FastAPI install nahi), asli browser + backend, proxy ke peeche aur `npm run build` local par baqi |
| 14 | Data Analyst: CSV upload (`POST /files`), analysis (Decimal, facts, charts), writer ko dataset source, SVG charts + analysis panel. 389 Python tests, 98 frontend unit tests, 214 browser checks, asal Postgres par attach SQL 11/11. `test_files_api.py` aur `/files` routes yahan chale nahi (FastAPI nahi). **n8n hata diya**: Day 17 mein delivery code mein (email + signed webhook). |
| 15 | SEO agent (audit code mein: HTML + Markdown, score, suggestions) aur Developer agent (safe paths, syntax check bina execute kiye, 1 repair, needs_review) likhe. `_defang` ka bug theek kiya (sirf `<source>` neutral hota tha). 480 Python tests, 112 frontend unit tests, 242 browser checks, 14 mutants pakre. Worker wiring, FastAPI wale 5 test files, asli model aur `npm run build` yahan nahi chale. |
| 16 | Resume (saved plan + complete steps bache, interrupted steps dobara), `POST /tasks/{id}/retry` (budget sirf barhta hai), migration 0002 `attempt_base` (fencing token kabhi reset nahi), Retry panel. 504 Python tests, 118 frontend unit tests, 272 browser checks, asli Postgres par 38 SQL checks, 20 mutants pakre. Retry service/route aur `DbResumeStore` ORM ke raste se, Alembic khud, asli model aur `npm run build` yahan nahi chale. |
| 17 | Approvals + delivery (Python mein, n8n ke baghair): migration 0003, approvals API (approve/reject/resend), SMTP email aur HMAC-signed webhook, delivery pump (retry 3, stale = failed, resend), Approvals page, New task delivery section. 581 Python tests (asli local SMTP/HTTP servers par senders), 20 Python mutants pakde, asal Postgres par 52 SQL checks, 129 frontend unit tests, 305 browser checks. Approvals routes, `DbQueue.complete`, `DbDeliveryStore` (FastAPI/SQLAlchemy), asli SMTP provider aur `npm run build` yahan chale nahi |
| 18 | Reports: `GET /tasks/{id}/report?format=pdf\|docx` (on demand, kuch store nahi), neutral block model + PDF (reportlab) aur Word (python-docx) drawer, simulated labelling, safe file name, Download PDF/Word buttons. 599 Python tests (asli PDF/DOCX bana kar wapas parhe), 14 mutants pakde, Word file LibreOffice mein khuli, 132 frontend unit tests, 326 browser checks (asli downloads). Route/service (FastAPI/SQLAlchemy), asli MS Word aur `npm run build` yahan chale nahi |
| 19 | Dashboard polish: Overview (30 din ka khulasa, recent tasks, templates), Usage page (7/30/90 din, roz/agent/model), Memory page (notes, 50 tak, agents abhi nahi parhte), 5 task templates. 617 Python tests, SQL asli Postgres 16 par (12 checks + 8-way race), 13+10 mutants pakde, 146 frontend unit tests, 382 browser checks. Naye routers (FastAPI/SQLAlchemy) aur `npm run build` yahan chale nahi |
| 20 | Hardening: per-IP rate limits, body-size limit, Origin check, security headers, strict CORS, production guards, `docs/SECURITY.md`, 429 handling in the app. 678 Python tests (61 naye, ASGI harness se), 41 mutants pakde, 160 frontend unit tests, 393 browser checks. FastAPI ke raste ki wiring, `npm run build`, pip-audit/npm audit aur penetration test yahan nahi hue |

## Har phase ke end par report

1. Kya implement hua
2. Kaunsi files bani ya badlin
3. Feature kaise kaam karta hai
4. Data flow
5. Test kaise karein, aur asal test result
6. Kya pending hai
