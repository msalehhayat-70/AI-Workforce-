# Changelog

## [1.0.0] - 2026-12-20
### Added
- `backend/Dockerfile` (python 3.12 slim, non-root user, `fonts-dejavu-core`, runtime packages only, `uvicorn --no-server-header`, one process) and `frontend/Dockerfile` (Node build, `nginx-unprivileged` serve).
- `frontend/nginx.conf`: static site, `/api/` proxy with buffering off (SSE), `X-Forwarded-For` overwritten with the real peer, `client_max_body_size 4m`, CSP and security headers on every non-API location, long cache for hashed assets and none for `index.html`.
- `docker-compose.yml`: `db` (unchanged, no profile) plus, behind `--profile app`, `migrate` (one-shot), `api`, `worker`, `web`. api and worker share one uploads volume; the API is not published, the database listens on 127.0.0.1 only; `AIW_TRUSTED_PROXY_COUNT=1`. Optional settings reach the containers from `.env` (`env_file`), never as empty values.
- `.env.example` (repo root, for compose), `.github/workflows/ci.yml` (backend with Postgres incl. migration up/down/up, frontend test and build, docker config and build, non-blocking dependency audit; read-only permissions, no secrets, no `pull_request_target`).
- `scripts/demo.py` (standard library only): register, login, task, wait, events, PDF and DOCX report, usage, approvals, logout; exit code 0 or 1.
- `docs/DEPLOYMENT.md`, `docs/DEMO.md`. `tests/test_release_static.py` (23 tests) and 2 frontend tests (no inline script, CSP).

### Fixed
- `httpx` was listed only under "testing" in `requirements.txt` but the real LLM, search and webhook calls import it at run time. A production image built without test packages would have failed on the first real call. It is now a runtime dependency.
- `index.html` had an inline theme script that the new CSP would block. It is now `public/theme-init.js`.
- `docs/SECURITY.md` wrongly said there is no per-user cap on live streams (`AIW_MAX_STREAMS_PER_USER`, default 5, exists since Day 13).

### Changed
- Version 1.0.0 (backend `config.py`, frontend `package.json`, compose image tags).

### Verification
- 23 release static tests pass; mutation-checked. `docker compose --profile app config` run for real: valid with `.env`, clear error without, and `docker compose up -d db` needs no `.env`. `scripts/demo.py` 12/12 steps against the mock API (real PDF and DOCX bytes) and exit code 1 when the API is down.
- The app was run in real Chromium under the exact headers parsed from `nginx.conf` (a small server standing in for nginx, `/api` forwarded to the mock API): theme script from its own file, sign-in, report download, no CSP violation, no console errors (6/6). The same check fails on the old inline script (Chromium blocks it).
- 32 mutants of the release files (compose, Dockerfiles, nginx, CI, demo, versions) were all caught by the release tests.
- **Not run here**: `docker build`, `docker compose up`, nginx itself, and the GitHub Actions workflow.

## [0.20.0] - 2026-12-20
### Added (backend)
- `app/security/`: sliding-window `RateLimiter`, per-route `policy`, and pure-ASGI middlewares: `RateLimitMiddleware` (429 + `Retry-After`), `BodyLimitMiddleware` (413/400), `OriginCheckMiddleware` (403 on refresh/logout), `SecurityHeadersMiddleware`.
- Settings: `AIW_RATE_LIMIT_ENABLED`, `AIW_TRUSTED_PROXY_COUNT`, `AIW_MAX_BODY_BYTES`. Production now refuses to start with `*`/`http://` CORS origins, insecure localhost webhook, or rate limiting off. `jwt_secret`, `database_url` and the webhook URL are redacted in `repr`.
- `main.py`: middleware wired in a fixed order; CORS methods/headers are lists, not `*`; `expose_headers` for `Content-Disposition`, `Retry-After`, `X-Request-ID`; docs/redoc/openapi off in production. Version 0.20.0.
- Tests: `test_ratelimit.py`, `test_security_middleware.py`, `test_security_static.py`, `asgi_harness.py`, `conftest.py` (turns rate limiting off for the existing API tests).
- `docs/SECURITY.md`: controls, how each was verified, what is not covered, production checklist. `.env.example` updated.

### Added (frontend)
- One plain message for HTTP 429 on every page (`lib/errors.ts`); a bare 429 (proxy) is treated the same.
- A rate-limited refresh no longer signs you out.
- `tests/errors.test.ts`, `tests/security.test.ts` (7 static checks on the frontend code), and 4 new client tests.

### Fixed
- The retry panel reported any 429 as "too many active tasks"; a real rate limit now has its own message.

### Verification
- 678 Python tests runnable here pass (61 new). 41 mutants caught, 2 redundant-guard survivors. 160 frontend unit tests, 393 browser checks.
- **Not run here**: the app through FastAPI (middleware order is checked by reading `main.py`), `npm run build`, `pip-audit`/`npm audit`, any load test or penetration test, and the existing API tests with the new `conftest.py` (they need FastAPI).

## [0.19.0] - 2026-12-20
### Added (backend)
- `GET /usage/summary?days=1..90`: your totals, zero-filled daily series, split by model and by agent, task counts by status (`app/usage/`).
- Memory notes: `GET/POST /memories`, `DELETE /memories/{id}` (`app/memory/`). Text cleaned and capped at 500 characters, 50 notes per user, enforced by a per-user advisory lock plus a capped insert. Another user's note is a 404.
- Tests: `test_usage_summary.py`, `test_memory_rules.py`. Version 0.19.0. No migration (the `memories` table already existed).

### Added (frontend)
- **Overview** rebuilt: summary tiles, recent tasks, template links, system status, workforce. Each part loads and fails on its own.
- **Usage** page: 7/30/90 day range, daily spend chart with table view, by agent and by model.
- **Memory** page: add, list and delete notes; says agents do not read them yet.
- **Task templates** on New task (five, plus `?template=` links). Replaces the three old example buttons.
- Sidebar: Usage and Memory are live; Agents and Settings remain "Soon".

### Fixed
- Overview and Usage use the existing `page-head` layout class.

### Verification
- 617 Python tests runnable here pass, 13 Python and 10 frontend mutants caught (1 harmless equivalent), SQL checked on real Postgres 16 (12 checks and an 8-way race). 146 frontend unit tests, 382 browser checks.
- **Not run here**: the two new routers through FastAPI and SQLAlchemy (not installable in the authoring environment), `npm run build`.

## [0.18.0] - 2026-12-19
### Added (backend)
- **PDF and Word reports**: `GET /tasks/{id}/report?format=pdf|docx`. `app/reports/`: `blocks.py` (neutral model, `clean_text`, caps, `slug`), `build.py` (task data to blocks; per-agent sections; Markdown subset; simulated labelling), `pdf.py` (reportlab, DejaVu fonts, unsupported glyphs replaced and noted), `word.py` (python-docx, footer page numbers, shaded notes, monospace code), `service.py` (ownership, readiness, build, render).
- Errors: `409 REPORT_NOT_READY`, `422 REPORT_FORMAT_INVALID`, `404` for another user's task. Headers: `Content-Disposition: attachment`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`.
- `requirements.txt`: `reportlab`, `python-docx`. Optional `AIW_REPORT_FONT_DIR`. Version 0.18.0.
- Tests: `tests/test_reports.py` (18 tests on real PDF and DOCX output).

### Added (frontend)
- **Report panel** on finished tasks: Download PDF and Download Word (authorised fetch, blob download, busy state, plain errors), `lib/report.ts` (readiness, safe file name, messages) with tests.

### Not changed on purpose
- The `reports` table is unused: reports are built on demand and nothing is stored.

### Verification
- 599 Python tests runnable here pass (18 new), 14 report mutants caught, a generated Word file opened and converted by LibreOffice, PDF pages checked by eye. 132 frontend unit tests, 326 browser checks.
- **Not run here**: the download route and `service.generate` through FastAPI and SQLAlchemy (not installable in the authoring environment), Microsoft Word itself, other PDF viewers, `npm run build`.

## [0.17.0] - 2026-12-18
### Added (backend)
- **Approvals and delivery, in Python (no n8n)**. Migration 0003: `tasks.delivery` (jsonb), and on `approvals`: `delivery_status` (none, queued, sending, sent, failed), `delivery_attempts`, `deliver_after`, `locked_until`, `delivered_at`, `delivery_error`; checks `ck_approvals_delivery_status`, `ck_approvals_delivery_attempts` and **`ck_approvals_delivery_needs_approval`**; unique `(task_id, action_type)`; a partial index for the delivery queue.
- `app/delivery/sql.py`: `COMPLETE_WITH_APPROVAL` (fenced: task goes to `waiting_approval` plus a pending approval, or `completed`), `LIST_APPROVALS`, `GET_APPROVAL`, `DECIDE`, `RESEND`, `CLAIM_DELIVERY` (`SKIP LOCKED`, approved rows only), `FAIL_STALE`, `MARK_SENT`, `MARK_FAILED`.
- `app/delivery/message.py` (pure): `validate_email`, `clean_subject`, `pick_deliverable`, `build_payload`, `email_text`. `senders.py`: `EmailSender` (smtplib), `WebhookSender` (urllib, no redirects, HMAC headers), `verify_signature`. `pump.py`: `DeliveryPump` (claim, send, mark, backoff, 3 attempts). `store.py`: `DbDeliveryStore`.
- API: `GET /delivery/options`, `GET /approvals`, `GET /approvals/{id}`, `POST /approvals/{id}/approve|reject|resend`. `POST /tasks` takes an optional `delivery` and answers `422 DELIVERY_NOT_CONFIGURED` for a channel the server does not offer. `TaskOut.delivery`.
- Handler: the result carries a `deliverable`; `DbQueue.complete` turns it into an approval when the user chose delivery. The executor's `RunSummary` now exposes step outputs.
- Settings: `AIW_SMTP_*`, `AIW_DELIVERY_WEBHOOK_URL`, `AIW_DELIVERY_WEBHOOK_SECRET`, `AIW_DELIVERY_ALLOW_INSECURE_LOCALHOST`, `AIW_DELIVERY_LEASE_SECONDS`, `AIW_DELIVERY_POLL_SECONDS`. The worker starts a delivery thread.
- ORM: `Task.delivery`, `Task.attempt_base`, the new `Approval` columns. The schema parity test now also reads migrations 0002 and later.
- Tests: `test_delivery_message`, `test_delivery_senders` (real local SMTP and HTTP servers), `test_delivery_pump`, `test_delivery_handler`.

### Added (frontend)
- **Approvals page** (`/approvals`, now live in the sidebar): To review and Decided tabs, the exact message in a scrolling box, Approve and send, Don't send, delivery status with polling, Send again, sample banner.
- **Delivery section** on New task (only configured channels), a banner on a task that is waiting for approval, `lib/approvals.ts` with parsers and tests.

### Fixed
- After an action on the Approvals page the refresh used to erase its error message at once; the message now stays.

### Verification
- 581 Python tests runnable here pass (61 new). 20 Python mutants caught. 52 SQL checks on a real PostgreSQL 16 plus 9 SQL mutants (7 caught, 2 survivors explained in the README). 129 frontend unit tests and 305 browser checks pass.
- **Not run here**: the approvals routes, `DbQueue.complete` and `DbDeliveryStore` through SQLAlchemy and FastAPI (not installable in the authoring environment), a real SMTP provider, a real webhook receiver, Alembic itself, `npm run build`.

## [0.16.0] - 2026-12-17
### Added (backend)
- **Resume**: `app/graph/resume.py` (pure `build_resume`), `app/graph/resume_store.py` (`DbResumeStore`), `RESET_STEPS` fenced SQL. A claimed task with a valid saved plan is not planned again; finished steps are kept, interrupted, failed and skipped ones run again. `run_plan(done=...)`, `RunSummary.resumed`, `task_resumed` event, `resumed_steps` in the result.
- **Retry from the failed step**: `POST /tasks/{id}/retry` (optional `budget_usd`, raise only, at most $20), `RetryRequest`, `task_service.retry_task`, `app/services/task_sql.py`, `task_retry_requested` event.
- **Migration 0002**: `tasks.attempt_base` (with a check `0 <= attempt_base <= attempts`). Claim and expiry now count `attempts - attempt_base`; `Claim.run_attempt` / `Claim.tries`.
- Tests: `test_resume` (22 tests), a `RetryRequest` test in `test_task_schemas`.

### Added (frontend)
- **Retry panel** on failed tasks: how many steps are kept, a budget field (doubled when the task ran out of budget; keep or raise only), plain messages for 409, 429, 422 and network errors. `lib/retry.ts`, `components/RetryPanel.tsx`, `retryTask()`; 6 unit tests (118 total). Version 0.16.0.
- Inputs now show a visible focus outline (before, only the border colour changed).

### Verified
- 504 Python tests pass in the runnable subset; 118 frontend unit tests; 272 browser checks; 38 SQL checks on a real PostgreSQL 16 (including a retry race with one winner and migration 0002 up, down and up); 10 SQL and 10 Python mutants caught. Light, dark and 375px screenshots reviewed.
- **Not run here**: the retry service and route, `DbResumeStore` and the worker wiring against a real database through SQLAlchemy, the five FastAPI/SQLAlchemy test files, Alembic itself (the SQL files were run with `psql`), a real model, `npm run build`.

## [0.15.0] - 2026-12-16
### Added (backend)
- **SEO agent**: `app/seo/audit.py` (HTML via `html.parser` and Markdown audits, issues with severity and fix, score, keywords, rule-based meta suggestions), `app/agents/seo.py` (audits pasted HTML or the writer's draft; a real model may suggest title, description and keywords, accepted only within length limits; never fetches URLs).
- **Developer agent**: `app/agents/developer.py` and `app/devcheck/syntax.py` (safe paths, <= 6 files, 40,000 chars each, syntax check without execution for Python, JSON, HTML, CSS, JavaScript and TypeScript, one repair round, `needs_review`). Registered in the worker only when the provider is not `fake`; SEO is always registered.
- Tests: `test_seo_audit` (21), `test_seo_agent` (13), `test_devcheck` (57), `test_developer_agent` (13).

### Fixed
- `_defang` only neutralised `<source>`. SEO (`<page>`), Developer (`<context>`) and Analyst (`<task>`, `<facts>`) fences could be closed by text inside the data. It now covers every fence tag (`FENCE_TAGS`), with a test per tag.

### Added (frontend)
- SEO panel: score and meter, issues grouped Must fix / Should fix / Tip with how-to-fix lines, suggested search listing (with who wrote it and length against the limits), keywords, stats.
- Code panel: one box per file with its syntax status, copy button, scroll inside the box, shown as plain text only; clear "never run" notice; failed or unchecked files are never labelled OK.
- `lib/seo.ts`, `lib/developer.ts`, 14 new unit tests (112 total). Version 0.15.0.

### Verified
- 480 Python tests pass in the runnable subset; 112 frontend unit tests; 242 browser checks (112 + 38 + 64 + 28) in Chromium; 14 backend mutants caught (2 equivalent survivors). Light, dark and 375px screenshots reviewed.
- **Not run here**: the worker wiring (`app/worker/__main__.py`), the five FastAPI/SQLAlchemy test files, a real model, `npm run build`.

## [0.14.0] - 2026-12-16
### Added (backend)
- **Data Analyst**: `app/data/` (`table.py` safe CSV parser: BOM, delimiter detection, row/column/cell limits, ragged rows counted; `profile.py` Decimal stats; `insights.py` facts F1..Fn and up to 5 charts; `disk.py` safe names and reads; `sql.py`, `store.py`), `app/agents/analyst.py` (numbers from code, model only phrases them, every number checked against cited facts, retry then rules fallback with a note, `simulated: false`).
- **Uploads**: `POST /files` (JSON, `.csv`, 2 MB, parsed at upload), `DELETE /files/{id}` (409 if attached), `TaskCreate.file_id`, `TaskDetail.file`. Server-generated `{uuid}.csv`, atomic attach in the create transaction, per-user cap of 5 unused files. No migration (the `files` table already existed).
- Manager knows about the file: rules planner forces an analyst step, LLM planner is told and repaired if it ignores the file. Worker uses the real analyst only when a file is attached.
- Writer: the dataset is a citable source "Dataset: file.csv".
- Settings: `AIW_UPLOAD_DIR`, `AIW_MAX_UPLOAD_BYTES`, `AIW_MAX_UNATTACHED_FILES`; version 0.14.0. `StepOut` now carries `output` and `error`.
- Tests: `test_data_analysis` (66), `test_analyst_agent` (22), `test_file_attach` (28), `test_files_api` (11, needs FastAPI and Postgres).

### Added (frontend)
- CSV picker on New task (browser pre-check, upload, chip with rows/columns/size, replace, remove, cleanup when you leave without creating a task).
- Analysis panel on the task page: summary, key findings with fact chips, charts, column table, "The numbers behind this".
- Hand-written SVG charts (bar, histogram, line): one series, no legend, hover and keyboard tooltips, "View as table", light and dark colours checked with the dataviz validator, laid out at real width so text stays readable on phones.
- `lib/chart.ts`, `lib/analysis.ts`, `api/files.ts`, `components/Chart.tsx`. 21 new unit tests (98 total).

### Changed
- **n8n removed from the plan.** Day 17 now builds delivery in code (SMTP email and an HMAC-signed webhook) instead of an external automation tool. Docs updated; no code ever used n8n.
- New task notice no longer says agents are "not connected".

### Tested here
- 389 Python tests pass (everything that does not need FastAPI/SQLAlchemy), 98 frontend unit tests, 214 browser checks (112 + 38 + 64, mock API). Mutation checks on the parser, profile, insights, analyst, planner, handler and file safety. Real Postgres 16: attach SQL 11/11 (race: exactly one task wins), cascade deletes.
- **Not run here**: `test_files_api.py`, the `/files` routes, `FileService`, `DbFileStore` (no FastAPI/SQLAlchemy in the sandbox), a real model, `npm run build`.
- Bugs found and fixed on the way: x labels colliding at the end of a line chart, negative bar labels over category names, charts unreadable on phones, tables widening the page on phones.

## [0.13.0] - 2026-12-12
### Added (backend)
- **Live stream** `GET /tasks/{id}/stream` (Server-Sent Events): `task_event` (id = event id), `progress` (task + step statuses, sirf badalne par), `end`, `reconnect`, keep-alive comment. Auth wahi Bearer header; doosre ka task stream shuru hone se pehle 404; `Last-Event-ID` ya `?after=` se resume
- `app/streaming/sse.py`: pure async generator (nakli database/clock ke saath test hota hai). At-least-once delivery, `sent` set se duplicate band, task khatam hone ke baad ek round aur taake aakhri event gum na ho, `max_seconds` par `reconnect`, DB error par saaf `error` event (andar ki tafseel bahar nahi), client cancel ko nigalta nahi
- `app/streaming/sql.py`: events ka **overlap window** (`id > :after OR created_at > now() - 10s`). Wajah: do parallel steps alag connections se likhte hain, id commit se pehle milti hai, is liye id 11 id 12 ke baad commit ho sakti hai aur `id > last` use hamesha ke liye kho deta. `ORDER BY (id > :after) DESC, id`: 10s mein 200+ events hon to nayi rows purani window rows se dab na jayen (asal Postgres par ye bug mila aur theek hua)
- `app/streaming/limiter.py`: ek user ki zyada se zyada 5 streams; `Lease.release()` idempotent (generator ka `finally` aur response ka background task dono release karte hain)
- Route: ownership check ke baad `db.close()` (5 minute ki stream ke liye connection pool mein wapas), 429 `TOO_MANY_STREAMS`, headers `Cache-Control: no-cache, no-transform` aur `X-Accel-Buffering: no`
- Events API aur stream ab `step_id` bhi dete hain (timeline ke liye)
- Settings: `AIW_STREAM_POLL_SECONDS`, `AIW_STREAM_HEARTBEAT_SECONDS`, `AIW_STREAM_MAX_SECONDS`, `AIW_MAX_STREAMS_PER_USER`; version 0.13.0
- Tests: `test_streaming.py` (27)

### Added (frontend)
- Task page ab live: stream sirf "kuch badla" batati hai, asal haal hamesha `GET /tasks/{id}` se (isliye missed/duplicate message state kharab nahi karta)
- `lib/sse.ts` (parser: chunk kahin se bhi toote, CRLF, comments), `lib/live.ts` (reconnect: backoff 1/2/4/8/15s, `Last-Event-ID`, 6 lagatar nakami ya purane browser par polling fallback, server `error` ya khali band stream nakami gini jati hai), `api/stream.ts` + `apiStream` (EventSource header nahi bhej sakta, token URL mein nahi jana chahiye, is liye fetch)
- **Agent graph** (`lib/graph.ts`, `components/LivePanel.tsx`): plan ka DAG SVG mein, column = sab se lambe raaste ki gehrai, running node glow, active edge animate, done/failed/skipped halat, "N agents are working at the same time"; reduced-motion ka khayal
- **Timeline** (`lib/timeline.ts`): har step ki bar, chalta hua step barhta rehta hai, overlap par "ran in parallel", skipped marker
- Badge: Live / Reconnecting… / Updating every few seconds
- CSS fix: `.page` grid column `minmax(0, 1fr)` (chauda graph mobile par poora page phaila deta tha)
- Tests: 36 naye (sse 9, live 12, graph + timeline 15), total 77

### Test status
- Yahan chala aur pass: 243 Python tests (streaming 27), 77 frontend unit tests, 150 browser checks (112 purane + 38 naye, mock API ke saath), asal Postgres 16 par stream SQL ke 18 checks (late commit wali race, window, ordering, step_id), Day 10 SQL (16) aur QA SQL (9) dobara pass. `tsc --strict` live modules par saaf
- Mutation checks: backend ke 11 aur frontend ke 12 mutants, har dafa tests fail hue (kuch mutants infinite loop bana kar hang hue: wo bhi pakre gaye). Do asal bugs mile aur theek hue: SQL ordering (naye events purane window events ke neeche dab jate the) aur khali band stream kabhi nakami nahi ginti thi
- **Yahan test NAHI hua:** `/stream` route khud (FastAPI install nahi), asli browser + asli backend, aur proxy ke peeche (nginx buffering). `npm run build`
- **Aap ke PC par baqi:** `pytest`, `npm install && npm test && npm run build`, phir uvicorn + `python -m app.worker` + `npm run dev` chala kar task banayein: status, activity, graph aur timeline bina refresh ke badalne chahiye (Live badge). Dev tools mein `/stream` request EventStream ki tarah khuli dikhni chahiye

## [0.12.0] - 2026-12-11
### Added (backend)
- **Content writer** (`app/agents/writer.py`): upstream research findings se Markdown draft, citations `[S1]`; research outputs ek source-id space mein merge (URL se de-duplicate, ids ka takrao nahi); "Sources" list code banata hai (sirf cite kiye hue sources); anjaan citations final text se hata di jati hain
- **QA reviewer** (`app/agents/qa.py`): code ke checks (chhota draft, placeholder text, anjaan source cite, sources hon to citation lazmi) + asli model par success criteria ke khilaf AI review (score + major/minor issues). **Faisla code karta hai:** pass tabhi jab koi major issue na ho aur score >= 70. Review parha na jaye to code ke checks par faisla aur note
- **Revision loop** (step ke andar, sirf kharab step dobara): fail par QA ke notes ke saath dobara likhna, max 2 revisions (zyada se zyada 3 drafts + 3 reviews, yani 6 model calls). Limit ke baad draft `needs_review: true` ke saath wapas, chupke se "achha" nahi
- `qa_reviews` table ab bharti hai: `DbStepSink.finished` usi transaction mein reviews likhta hai (`graph/sql.py` `INSERT_QA_REVIEW`, `graph/qa_rows.py` ghalat rows chhod deta hai taake CHECK constraint step na toray)
- Offline mode (fake model): draft research findings ko saaf "sample" label ke saath dobara tarteeb deta hai (koi model call nahi), QA sirf code checks. Upstream research sample ho to draft bhi `simulated`
- Task result: `needs_review` count aur message mein "need your review"; `RunSummary.needs_review`
- `make_manager_handler(..., runner_factory(claim, plan))`: factory ko ab plan bhi milta hai (QA ko success criteria chahiye); version 0.12.0
- Tests: `test_writer_qa.py` (23)

### Added (frontend)
- Content step ke neeche "Draft": QA badge ("Passed ... after 1 revision" / "Needs your review"), safe Markdown (headings, bullets, paragraphs; raw HTML text ban kar dikhta hai), citation chips (sirf maujood sources), sources used (safe links), quality notes, revision history, sample/needs-review banners
- `src/lib/content.ts`, `tests/content.test.ts` (6 naye, 41 total). QA ka faisla na parha jaye to "needs review" dikhta hai, kabhi chupke se "pass" nahi

### Test status
- Yahan chala aur pass: 216 Python tests (Writer/QA 23). **Mutation checks:** verdict rule, score threshold, unknown-citation check, revision limit, forged-citation removal, writer ko feedback, simulated flag, id remapping, needs_review flag tod kar dekhe: har dafa tests fail hue
- Asal Postgres 16 par QA-history SQL: 9 checks (reviews step ke saath ek hi transaction mein, ghalat verdict/score/revision CHECK se reject aur poora step rollback, re-plan par reviews CASCADE se hat jate hain); Day 10 step SQL ke 16 checks dobara chalaye: koi regression nahi
- 41 frontend unit tests, 112 browser checks (mock API), screenshots dekh kar layout theek
- **Yahan test NAHI hua:** asli model ka likhna/review karna (key nahi): prompts aur JSON handling sirf scripted fake model ke saath test hui. Asli Tavily (Day 11) bhi abhi tak live nahi chali
- **Aap ke PC par baqi:** `pytest` poora (FastAPI/SQLAlchemy yahan install nahi: `DbStepSink` ka naya hissa, tasks API, config, `StepOut` test), `npm run build`, end to end. Asli test: `.env` mein Tavily + asli LLM key, phir "Research X and write a blog post" jaisa task; draft ke neeche QA badge aur `qa_reviews` table check karein

## [0.11.0] - 2026-12-11
### Added (backend)
- **Research agent** (`app/agents/research.py`): step ki instruction se 1-3 search queries, web search, URL se de-duplicate (max 8 sources, ids S1..Sn), phir model se JSON summary (summary, findings jin ke saath source ids, gaps). **Code check karta hai:** maujood na hone wale source ids hata diye jate hain, bina source wali finding gir jati hai, sizes capped; ghalat jawab par ek repair round, phir saaf message ke saath step fail
- **Search** (`app/search/`): `fake` (offline, `.invalid` addresses, default) aur `tavily` (`POST api.tavily.com/search`, Bearer key, `include_raw_content: text`). Non-http(s) / password wale / khali URLs drop. Errors: 401 key, 432/433 limit, 429/5xx retryable (Retry-After); messages mein key kabhi nahi
- **Hamara server search results ke URLs par khud request nahi bhejta** (Tavily page ka text deta hai): SSRF ka rasta hi nahi. Direct fetcher (DNS pinning ke saath) baad ke liye
- Web text untrusted: `<source>` tags ke andar, andar ke tags neutralise, model ko hidayat par amal na karne ko kaha jata hai
- `app/agents/router.py` (`AgentRouter`): research asli agent par, baqi agents abhi simulated. `make_manager_handler(..., runner_factory)`: runner task-wise banta hai (agent ko apna task id milta hai)
- Result ab imandar: `real_steps`, `simulated_steps`, `demo` sirf tab true jab koi step simulated ho; message mein asli aur simulated steps ka hisaab. `RunSummary.simulated`
- API: `StepOut` mein `output` aur `error` (sirf task ke malik ko dikhte hain)
- Settings: `AIW_SEARCH_PROVIDER`, `AIW_TAVILY_API_KEY`, `AIW_SEARCH_RESULTS_PER_QUERY`, `AIW_SEARCH_TIMEOUT_SECONDS`; worker `tavily` par key ke baghair shuru nahi hota; version 0.11.0
- Tests: `test_search.py` (26), `test_research_agent.py` (25), `test_manager_handler.py` (3 naye), `test_task_schemas.py` (1 naya, yahan chala nahi)

### Added (frontend)
- Research step ke neeche "Research findings": summary, findings par citation chips, "Not covered", sources ki list (title + snippet). Links sirf http(s), `rel="noopener noreferrer nofollow"`, `javascript:` waghera link nahi banta. Fake data par "Sample data only" banner aur step "Simulated"; asli research par "Done"
- Step ka apna `simulated` flag use hota hai (task ka demo flag sirf purane data ke liye). Failed/skipped step ki wajah dikhti hai
- `src/lib/research.ts` (har cheez validate hoti hai), `tests/research.test.ts` (4 naye, 35 total)

### Test status
- Yahan chala aur pass: 193 Python tests (search 26, research agent 25, manager, graph, runner, LLM). **Mutation checks:** source-id check, no-source rule, tag defanging, URL de-dupe, simulated flag, URL scheme check, `is_http_url` tod kar dekha: har dafa tests fail hue
- 35 frontend unit tests, 103 browser checks (mock API), screenshot dekh kar layout theek
- **Yahan test NAHI hua:** asli Tavily call (is environment mein network/key nahi): request/response docs ke mutabiq likhe hain magar live service par chale nahi
- **Aap ke PC par baqi:** `pytest` poora (FastAPI/SQLAlchemy yahan install nahi: `StepOut` ka naya test, tasks API, config), `npm run build`, end to end; asli test ke liye `.env` mein `AIW_SEARCH_PROVIDER=tavily`, `AIW_TAVILY_API_KEY`, asli LLM key, phir ek research wala task

## [0.10.0] - 2026-12-09
### Added (backend)
- **Graph executor** (`app/graph/`): plan ko dependency graph ki tarah chalata hai. Jo step ready ho (uski saari dependencies complete) foran shuru, independent steps parallel (`AIW_WORKER_MAX_PARALLEL_STEPS`, default 3). `executor.py`, `state.py` (SharedState: har step sirf apni key mein likhta hai, step ko sirf apni dependencies ke outputs milte hain), `runner.py` (`StepRunner` interface, `StepFailed`, `SimulatedRunner`), `sql.py` + `store.py` (`DbStepSink`)
- Step fail ho to us par depend karne wale steps `skipped` (wajah ke saath); baqi independent branches chalti rehti hain. Koi step fail ho to task `failed` (chhota count message; step-level retry Day 16)
- Step ki har tabdeeli fenced (`attempts = :attempt`, task `planning`/`running`) aur status guarded (`pending -> running -> completed/failed`, `pending -> skipped`); tabdeeli + event ek transaction mein. Naye events: `step_started`, `step_completed`, `step_failed`, `step_skipped`
- Cancel/takeover: write refuse ho to executor ruk jata hai (`TaskAborted`); lambe step ke dauran bhi cancel 0.5s mein pakra jata hai
- Worker ab plan banane ke baad usay chalata hai; result `{demo, steps, plan_source, simulated_steps, max_parallel_steps, message: "Plan created and every step was simulated. No real AI agents ran yet."}`. `make_manager_handler(..., runner, sink_factory, max_parallel)`; runner na diya ho to purana plan-only raasta
- Setting `AIW_WORKER_MAX_PARALLEL_STEPS` (`.env.example` mein bhi); version 0.10.0
- Tests: `test_graph_executor.py` (17), `test_manager_handler.py` (4 naye)
- **Faisla:** LangGraph is environment mein install nahi ho saka, is liye test ke baghair us ka code nahi likha. Chhota dependency-free executor banaya jis ke interfaces par asli agents (aur baad mein LangGraph wrapper + checkpointing) lag sakte hain

### Added (frontend)
- Demo task ke completed steps "Simulated" dikhte hain ("Done" nahi, kyunke koi asli agent nahi chala); `skipped`/`failed` steps ka alag label aur rang
- 1 naya unit test (31 total)

### Test status
- Yahan chala aur pass: 139 Python tests (graph executor 17, manager, worker runner, LLM gateway/providers). Asal threads par: do independent steps ek saath andar hone chahiye (barrier), dependent steps overlap nahi karte, parallel limit, ready hote hi shuru, failure par skip, cancel. **Mutation checks:** parallelism, skip rule, limit, readiness check, cancel check, refused-write check tod kar dekha, har dafa tests fail hue
- Asal Postgres 16 par step SQL: 16 checks (fencing, status transitions, cancelled task reject, event step_id aur step delete par event rehta hai, 4 alag connections ek saath alag steps khatam karte hain, 4 connections ek hi step par race: sirf ek jeetta hai). Fencing, status guard, task-status gate hata kar dekha: checks fail hue
- 31 frontend unit tests, 94 browser checks (mock API) pass
- **Aap ke PC par baqi:** `pytest` poora (FastAPI/SQLAlchemy yahan install nahi: `DbStepSink`, `test_worker_queue.py`, config tests, tasks API), `npm run build`, end to end (uvicorn + `python -m app.worker` + `npm run dev`: Activity mein independent steps ek saath start hone chahiye), asli provider par plan

## [0.9.0] - 2026-12-09
### Added (backend)
- **Manager** (`app/manager/`): request se validated plan. `catalogue.py` (agents: research, data_analyst, content, seo, developer; max 8 steps), `plan.py` (pydantic schema, `validate_plan`, `parse_plan`, `execution_levels`), `rules.py` (offline keyword planner), `planner.py` (LLM planner with up to 2 repair rounds), `sql.py` + `store.py` (plan save), `handler.py` (worker handler)
- Validation code mein: step limit, unique/valid ids, known agents, self-dependency, duplicate/missing dependency, cycle (Kahn). Model ka diya hua `source` ignore hota hai
- `fake` provider par offline rules (koi LLM call/cost nahi, source `rules`); asli provider par LLM JSON (source `llm:<model>`). User ka text `<task>` tags mein
- Plan save ek transaction mein: fenced `UPDATE tasks SET plan` (`attempts = :attempt`, status planning/running), purane `task_steps` delete, naye insert (`created_at = clock_timestamp()` taake plan ka order mehfooz rahe), event `plan_created`. Retry par duplicates nahi banti
- Worker ab Manager handler chalata hai (`app/worker/__main__.py`). Plan error / budget / key ke masle par retry nahi (safe message ke saath `failed`); waqti LLM error par retry. Task ek imandar demo result ke saath complete hota hai ("Plan created. Agents are not connected yet, so the steps were not executed.")
- Purana demo handler (`app/worker/handlers.py`) code mein rakha hai (tests us par chalte hain) magar worker usay ab istemal nahi karta; `AIW_WORKER_DEMO_STEP_SECONDS` ab default worker par asar nahi karta
- Tests: `test_manager_plan.py`, `test_manager_planner.py`, `test_manager_handler.py`

### Added (frontend)
- Task page par **Plan** panel (goal, deliverable, steps count, "Made by" offline rules / AI model, "Done when" criteria) aur **Steps** panel (agent ka rang aur naam, step id, "after s1, s2", status). Steps plan ke order mein dikhte hain. Pending step "Waiting"; task khatam ho jaye to "Not run"
- `src/lib/plan.ts`, `src/components/PlanPanel.tsx`, 9 naye unit tests (`tests/plan.test.ts`)

### Fixed
- Ek transaction mein insert hue steps ka `created_at` same hota hai, is liye API unhein random uuid order mein deti. Ab `clock_timestamp()` se insert order mehfooz hai (Postgres par verify) aur frontend plan ke order se bhi sort karta hai
- `rule_based_plan` bohat chhote request par (1-2 characters) crash karta tha; ab goal ka default hai

### Test status
- Yahan chala aur pass: 118 Python tests (Manager 59, worker runner, LLM gateway/providers). Validator mutation checks (cycle, unknown agent, step limit tod kar dekha, tests fail hue)
- Asal Postgres 16 par plan-save SQL: 17 checks (purana worker likh nahi sakta, steps replace hote hain duplicate nahi, rollback purane steps rakhta hai, ghalat agent aur duplicate key reject, steps ka order, task delete par CASCADE). Fencing hata kar aur order fix hata kar dekha: checks fail hue
- 30 frontend unit tests, 92 browser checks (mock API) pass; screenshot dekh kar layout theek
- **Aap ke PC par baqi:** `pytest` poora (FastAPI/SQLAlchemy yahan install nahi: `DbPlanStore`, `test_worker_queue.py`, config tests, tasks API), `npm run build`, asli provider par plan (`python -m app.llm` ke baad ek task), end to end (uvicorn + `python -m app.worker` + `npm run dev`)

## [0.8.0] - 2026-12-08
### Added (backend)
- **LLM gateway** (`app/llm/`): ek hi raasta har LLM call ke liye. Providers: `fake` (default, koi paisa/network nahi), `gemini`, `anthropic` (REST via `httpx`, key header mein)
- Retry sirf waqti errors par (429/5xx/timeout/connection): exponential backoff + jitter, provider ka `Retry-After` maana jata hai (cap 30s). 401/403/400 par foran ruk jata hai
- **Budget guard:** `spent >= budget_usd` ho to provider ko call hi nahi jati, task seedha `failed` ("reached its budget limit")
- **Cost log:** har kamyab call `llm_usage` mein (tokens, model, cost, latency). Cost Decimal, 6 decimals par upar round. Thinking tokens output mein gine jate hain
- Prices `AIW_LLM_PRICES` se (code mein koi price nahi). Asli model ki price na ho to worker shuru hi nahi hota
- `python -m app.llm`: database ke baghair provider/key/model/price ki ek call se jaanch
- Worker: `PermanentFailure` (budget, ghalat key... par retry nahi), **background heartbeat** (lambi LLM call ke dauran lease zinda; cancel/takeover heartbeat se pakra jata hai aur result nahi likha jata)
- Demo handler ab gateway se ek AI call karta hai (fake default); result mein `summary` aur `llm {...}`
- `GET /tasks/{id}` mein `usage {calls, input_tokens, output_tokens, cost_usd}`
- Settings: `AIW_LLM_PROVIDER`, `_MODEL`, `_PRICES`, `_TIMEOUT_SECONDS`, `_MAX_ATTEMPTS`, `_BACKOFF_BASE_SECONDS`, `AIW_GEMINI_API_KEY`, `AIW_ANTHROPIC_API_KEY` (SecretStr: print mein chhupi hoti hain). `.env.example` mein worker aur LLM settings bhi
- Tests: `test_llm_gateway.py`, `test_llm_providers.py` (nakli HTTP transport), runner/schemas/config/tasks_api tests mein izafa

### Added (frontend)
- Task page: "AI usage" panel (kharcha vs budget, accessible budget meter, calls, tokens) aur result mein "AI restatement of your request"

### Test status
- Yahan chala aur pass: 72 Python tests. Gateway: retry+backoff+jitter, Retry-After aur cap, max attempts, permanent errors par retry nahi, budget (pehle se khatam / call ke beech khatam / zero budget), usage record, cost math aur round-up, usage record fail hone par jawab zaya nahi, provider request shape (Gemini roles, system, key header mein), response parsing (thinking tokens, blocked response), status code mapping, API key aur prompt error messages mein kabhi nahi. **Mutation checks:** budget check, retry limit, retry aur usage record tod kar dekha, har dafa tests fail hue.
- Asal Postgres 16 par `llm/sql.py` ki asal SQL: 15 checks (micro-dollar sums exact, per-task isolation, FK/CHECK rejects, step delete par cost row rehti hai, task delete par CASCADE, DB 6 decimals par round karta hai is liye gateway pehle round karta hai).
- 21 frontend unit tests, 80 browser checks (mock API) pass; screenshot dekh kar layout theek.
- **Aap ke PC par baqi:** `pytest` (FastAPI/SQLAlchemy/pydantic-settings yahan install nahi: `DbUsageStore`, usage in task detail, config tests, `test_tasks_api` ke naye tests), `python -m app.llm` asli provider par (yahan internet/key nahi, `httpx` wala `default_post` yahan nahi chala; provider ke HTTP mapping nakli transport se test hui, asli jawab ki shakal provider ke documented format par likhi gayi hai), `python -m app.worker` end to end, `npm run build`.

### Not done yet
- Asli agents (Day 9+). Streaming responses aur structured-output (JSON schema) support abhi gateway mein nahi: Manager (Day 9) ke saath aayenge. Retry-after ki HTTP-date shakal ignore hoti hai (backoff use hota hai). Usage ka dashboard Day 19.

## [0.7.0] - 2026-12-08
### Added (backend)
- Queue + worker (`python -m app.worker`): claim `FOR UPDATE SKIP LOCKED`, lease (`locked_until`) jo kaam ke dauran barhti hai, **fencing** `tasks.attempts` se (purana worker ya cancel hone ke baad update 0 rows), retry `max_attempts` tak phir `failed`, mare hue worker ki lease expire hone par task recover, retries khatam hone par `failed` (kabhi "running"/"queued" mein atka nahi rehta)
- Har state tabdeeli ke saath event ek hi transaction mein (`task_claimed`, `task_started`, `task_progress`, `task_completed`, `task_retry_scheduled`, `task_failed`)
- `GET /tasks/{id}/events` (ownership check, `?after=`)
- Demo handler: simulated run, result saaf "demo" likha; asli agents isay replace karenge
- Settings: `AIW_WORKER_POLL_SECONDS`, `_LEASE_SECONDS`, `_MAX_ATTEMPTS`, `_DEMO_STEP_SECONDS`
- Tests: `test_worker_runner.py`, `test_task_schemas.py` (DB ke baghair), `test_worker_queue.py` (alag test database par)

### Added (frontend)
- Task detail: "Activity" timeline, "Demo result" panel, status aur activity har 3 second apne aap update (task khatam hone par polling band)

### Changed
- Task events ka text user-facing English mein ("Task created and queued", "Task cancelled by you")
- ARCHITECTURE.md: status "approved, in progress" + decision 9 (queue ki tafseel); DATABASE_SCHEMA.md: queue semantics

### Test status
- Yahan chala aur pass: asal Postgres 16 par `worker/sql.py` ki asal SQL strings, 8 parallel workers x 120 tasks (koi task do baar nahi uthaya gaya), **mutation test**: bina `SKIP LOCKED` wali query ne 78 duplicates diye (yani test fail ho sakta hai), oldest-first order, lease expiry recovery, fencing (purana worker rejected), cancel jeet-ta hai, retry/max attempts, exhausted -> failed, events insert: 26 checks. 22 Python tests (runner fake queue ke saath, task schemas). 19 frontend unit tests. 75 browser checks (mock API).
- Do asli bug mile aur theek hue: (1) queued task jis ke attempts khatam hon kabhi claim na hota aur na fail hota -> ab `failed`. (2) Detail page par task "Completed" hote hi aakhri event ("Task completed.") polling band hone se gum ho jata tha.
- **Aap ke PC par baqi:** `pytest` (FastAPI/SQLAlchemy yahan install nahi: `DbQueue`, events endpoint, aur purane auth/task API tests), `test_worker_queue.py` (alag test database, SETUP_GUIDE dekhein), `python -m app.worker` asal Postgres par, `npm run build`. Yahan SQL psql se chali (values inline); psycopg ki parameter binding ka farq sirf aap ke PC par pakra ja sakta hai.

### Not done yet
- Asli agents (Day 9+); abhi sirf demo handler. Retry bina backoff ke. Claim query bohat bade tables par optimise karni hogi. Live SSE (Day 13), polling tab tak.

## [0.6.0] - 2026-12-06
### Changed
- **Register ab auto-login nahi karta.** `POST /auth/register` sirf account banata hai (201 user, koi token/cookie nahi). Frontend "Account created" animation dikhata hai (SVG circle + tick, `prefers-reduced-motion` ka khayal), phir sign in page khulta hai jahan email pehle se bhara hota hai aur banner "Account created. Sign in to continue." aata hai.

### Added (backend)
- Task API: `POST /tasks` (202), `GET /tasks` (status filter, search, pagination), `GET /tasks/{id}`, `POST /tasks/{id}/cancel`; sab ownership se filter, doosre ka task 404
- Active-task limit (`AIW_MAX_ACTIVE_TASKS_PER_USER`, default 10 -> 429), `task_created` / `task_cancelled` events
- `tests/test_tasks_api.py` (Postgres chahiye)

### Added (frontend)
- Pages: New task (counter, templates, budget), History (search, status filter, pagination, empty/error states), Task detail (two-step cancel, 404 state)
- Sidebar: New task aur History live; `tests/tasks.test.ts` (6 tests)

### Test status
- Yahan chala aur pass: 16 frontend unit tests; 66 browser checks (Chromium + mock API): register animation -> sign in, task create/validation, cancel (keep/confirm), history pagination/filter/search/empty, doosre ka task "not found", 429 message, mobile mein koi horizontal scroll nahi.
- Postgres 16 par asal SQL verify hui: ownership-filtered cancel (doosra user 0 rows, dobara cancel 0 rows), `%` aur `_` escape ke saath literal search, active count, user delete par tasks+events CASCADE.
- Browser test mein ek asli bug mila aur theek hua: page badalte waqt pager naya page number purani rows ke saath dikha raha tha.
- **Aap ke PC par baqi:** `pytest` (naye `test_tasks_api.py` aur badle hue `test_auth_api.py` samet; FastAPI/SQLAlchemy yahan install nahi), `npm run build`, asal backend + frontend ek saath.

### Not done yet
- Tasks queue mein rehte hain, koi agent unhein nahi uthata (Day 8+). Steps/plan/result abhi khali.

## [0.5.0] - 2026-12-05
### Added (frontend/)
- React 19 + Vite + TypeScript app, plain CSS design tokens, light/dark theme (flash-free, saved in localStorage)
- Login / Register page (client-side validation, friendly English error messages, accessible labels and errors)
- App shell: sidebar, theme toggle, sign out, skip link, responsive (mobile header + scrolling nav)
- Overview page: live System status (`/health`, `/health/db`, "Check again") and the 7-agent roster
- API client: access token memory mein, single-flight refresh on 401, session restore on reload, `ApiError` envelope parsing
- Chhota History-API router (`src/lib/router.tsx`)
- Vite dev proxy `/api` -> `http://localhost:8000`
- `tests/client.test.ts` (10 tests, `npm test`)

### Test status
- Yahan chala aur pass: 10 API-client unit tests; 33 browser checks (Chromium, mock API jo backend ka contract nibhati hai): redirects, validation, wrong-login message, register, reload session restore, theme persistence, db-down status, logout, duplicate email, offline message, mobile no horizontal scroll, koi console error nahi. Screenshots dekh kar mobile header, spacing aur roster rail theek ki.
- Colour contrast (WCAG AA 4.5:1) light aur dark dono mein verify.
- **Aap ke PC par baqi:** `npm install`, `npm run build` (yahan `vite` aur `@types/react` na hone ki wajah se `tsc` ka React hissa aur Vite build nahi chal sake; React-se-bahar ke type errors saaf hain), `npm run dev` asal backend ke saath.

### Decisions
- Tailwind/shadcn nahi (ARCHITECTURE.md mein decision 8).

### Not done yet
- Task pages (Day 6+), Approvals, History etc. sidebar mein "Soon" ke saath disabled hain.
- `package-lock.json` pehli `npm install` par banega; use commit kar dein.

## [0.4.0] - 2026-12-05
### Added
- Auth endpoints: `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me`
- Argon2id password hashing (`app/core/passwords.py`)
- Access token JWT HS256, 15 min (`app/core/tokens.py`); refresh token random opaque, 7 din, sirf hash DB mein
- Refresh token rotation: purana token ek atomic UPDATE se revoke; revoke ho chuka token dobara aaye to user ke saare sessions revoke (chori ka ishara)
- Refresh token httpOnly cookie (`aiw_refresh`, SameSite=Lax, path `/api/v1/auth`, production mein Secure)
- `get_current_user` aur `require_admin` dependencies
- Login mein wrong email aur wrong password ka ek jaisa jawab, aur timing barabar rakhne ke liye dummy hash
- `AppError` mein optional `headers` (401 par `WWW-Authenticate: Bearer`)
- Settings: `AIW_JWT_SECRET` (kam az kam 32 chars; production mein default secret ke saath start nahi hota)
- Tests: `test_tokens.py` (10), `test_config.py` (4), `test_auth_api.py` (14, Postgres chahiye)

### Test status
- Yahan chala aur pass: `test_tokens.py` (10) + `test_sqlfile.py` + `test_schema_parity.py` (6), compile check.
- Yahan real Postgres 16 par: refresh rotation ki SQL (pehla claim jeeta, dobara claim 0 rows, expired reject, reuse detect, revoke-all, do concurrent requests mein sirf ek jeeta).
- **Local par chalana baqi:** `test_config.py`, `test_auth_api.py`, `test_health.py`, aur Argon2 hashing (sandbox mein fastapi/sqlalchemy/argon2 installed nahi).

### Known limits
- Logout ke baad access token apni 15 minute ki muddat tak chalta hai (stateless JWT).
- Do tabs ek saath same refresh token se refresh karein to doosra "reuse" samjha ja sakta hai aur sab sessions revoke ho jate hain. Frontend refresh ek waqt mein ek hi bhejega (Day 5).
- Rate limiting Day 20 mein aayegi (roadmap).
- Cookie SameSite=Lax hai: frontend aur API alag domains par hon to deploy ke waqt SameSite=None; Secure chahiye hoga.

## [0.3.0] - 2026-12-03
### Added
- `docker-compose.yml`: Postgres 16 (sirf localhost par)
- 12 tables ka schema: `backend/alembic/sql/0001_initial_up.sql` / `_down.sql`
- Alembic setup (`alembic.ini`, `env.py`, migration `0001_initial`), SQL-first migration
- SQLAlchemy models (`app/db/models.py`), session (`app/db/session.py`), `app/db/sqlfile.py`
- `GET /api/v1/health/db` (database down ho to 503 `DATABASE_UNAVAILABLE`)
- `tests/schema_checks.sql` (17 behavioural checks), `test_sqlfile.py`, `test_schema_parity.py`
- Case-insensitive unique email (`lower(email)` index) aur queue ke liye partial index `ix_tasks_queue`

### Changed
- `test_health.py`: version ab settings se compare hota hai (hard-coded nahi)
- requirements: sqlalchemy, alembic, psycopg[binary]

### Test status
- Real Postgres 16 par: up, 17 checks, down, up dobara: PASS. Checks ko jaan-boojh kar tor kar fail hona bhi verify kiya.
- `test_sqlfile.py` + `test_schema_parity.py` (6 tests) pass; baqi Python (SQLAlchemy models, Alembic run, health tests) **local par chalana baqi** (sandbox mein fastapi/sqlalchemy/alembic installed nahi).

## [0.2.0] - 2026-12-02
### Added
- backend: FastAPI app factory, settings (`AIW_*` env), JSON logging with request id
- Unified error format `{"error": {code, message, request_id}}`
- `GET /api/v1/health`, request-id middleware, CORS
- pytest tests (8) for health, request id, error format

### Fixed
- Request-id validation now uses `fullmatch` (trailing newline was accepted by `$`)

### Pending
- FastAPI tests ab tak **chalay nahi gaye** (sandbox mein fastapi installed nahi tha). Local par `pytest` chalana baqi hai.

## [0.1.0] - 2026-12-01
### Added
- Architecture, agent workflows, database schema, API plan
- Project structure, roadmap, setup guide, README, .gitignore

### Pending
- Architecture approval
- Application code (Day 2 se)
