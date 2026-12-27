# API Plan

Base: `/api/v1`. Auth: `Authorization: Bearer <access_token>`. Status: **planned, abhi implement nahi**.

| Method | Endpoint | Kaam |
|---|---|---|
| GET | /health | Service check |
| POST | /auth/register | Account |
| POST | /auth/login | Access token + refresh cookie |
| POST | /auth/refresh | Naya access token |
| POST | /auth/logout | Refresh revoke |
| GET | /auth/me | Current user |
| POST | /tasks | Naya task (202 Accepted) |
| GET | /tasks | History, filter + pagination |
| GET | /tasks/{id} | Detail, plan, steps, result |
| POST | /tasks/{id}/input | Manager ke sawal ka jawab |
| POST | /tasks/{id}/plan/approve | Plan preview approve |
| POST | /tasks/{id}/cancel | Rokna |
| POST | /tasks/{id}/retry | Failed step se dobara |
| GET | /tasks/{id}/events | Activity log (JSON, `?after=`) |
| GET | /tasks/{id}/stream | SSE live stream (Day 13) |
| POST | /files | CSV upload (Day 14), JSON `{filename, content}` |
| DELETE | /files/{id} | Na-istemal upload hatana (Day 14) |
| GET | /tasks/{id}/logs | Execution logs |
| POST | /files | Upload |
| GET | /approvals | Pending approvals |
| POST | /approvals/{id}/approve, /reject, /resend | Faisla (Day 17 mein bana) |
| POST | /tasks/{id}/reports | PDF/DOCX banana |
| GET | /reports/{id}/download | Download |
| GET | /agents | Agent catalogue |
| GET | /usage/summary | Tokens aur cost |
| GET, DELETE | /memories, /memories/{id} | Memory dekhna / hatana |

Example:

```http
POST /api/v1/tasks
{ "request": "Mere shoe store ka competitor report banao", "file_ids": [], "budget_usd": 0.50 }

202 Accepted
{ "id": "<uuid>", "status": "queued" }
```

Error format: `{ "error": { "code": "TASK_NOT_FOUND", "message": "...", "request_id": "..." } }`

SSE stream authenticated `fetch` se parhi jati hai (browser ka EventSource header nahi bhej sakta); token URL mein kabhi nahi jata.

## Auth: implementation details (Day 4)

| Endpoint | Request | Response |
|---|---|---|
| POST /auth/register | `{email, password (8-128), name}` | 201 `{id, email, name, role, created_at}`. **Session nahi milta** (na token, na cookie): user ko is ke baad `/auth/login` karna hota hai (v0.6.0 se) |
| POST /auth/login | `{email, password}` | 200 same shape + refresh cookie |
| POST /auth/refresh | cookie `aiw_refresh` | 200 same shape + **naya** cookie (purana revoke) |
| POST /auth/logout | cookie | 204, token revoke, cookie clear |
| GET /auth/me | `Authorization: Bearer <access>` | 200 `{id, email, name, role, created_at}` |

Errors (sab `{"error": {code, message, request_id}}` format mein):

| Code | Status | Kab |
|---|---|---|
| VALIDATION_ERROR | 422 | email format, password < 8, name khali |
| EMAIL_TAKEN | 409 | email pehle se hai (case-insensitive) |
| INVALID_CREDENTIALS | 401 | email ya password ghalat, ya user inactive (ek hi message) |
| NOT_AUTHENTICATED / INVALID_TOKEN | 401 | token nahi diya / ghalat / expire. Header `WWW-Authenticate: Bearer` |
| INVALID_REFRESH_TOKEN | 401 | cookie nahi, expire, ya revoke ho chuka token |
| FORBIDDEN | 403 | admin-only endpoint par normal user |

Token design:
- Access token: JWT HS256, claims `sub, role, type=access, jti, iat, exp`, 15 minute. Frontend isay memory mein rakhe, localStorage mein nahi.
- Refresh token: random opaque string, 7 din, DB mein sirf SHA-256 hash. Cookie: httpOnly, SameSite=Lax, path `/api/v1/auth`, production mein Secure.
- Rotation: har refresh par naya token; purana ek atomic UPDATE se revoke hota hai. Revoke ho chuka token dobara aaye to us user ke saare refresh tokens revoke (chori ka ishara).
- Frontend ko CORS ke saath `credentials: "include"` use karna hoga, aur refresh requests ek waqt mein ek hi bhejni hongi.

## Tasks: implementation details (Day 6)

Sab endpoints ko `Authorization: Bearer <access>` chahiye. Har query user_id se filter hoti hai: doosre user ka task **404 TASK_NOT_FOUND** deta hai (403 nahi), taake id ka andaza na lag sake.

| Endpoint | Request | Response |
|---|---|---|
| POST /tasks | `{request (10-5000), file_id? (Day 14: apni, kisi task se na juri upload; 404 `FILE_NOT_FOUND`, 409 `FILE_IN_USE`), title? (<=120, warna request se banta hai), budget_usd? (>0, <=20, default 0.50)}` | 202 Task `{id, title, request, status:"queued", budget_usd, created_at, completed_at}` + `task_created` event |
| GET /tasks | `?status=&q=&page=1&page_size=20` (page_size 1-50, q <=100 chars, title ya request mein case-insensitive search; `%` `_` literal) | 200 `{items, total, page, page_size}`, naya pehle |
| GET /tasks/{id} | | 200 Task + `plan`, `result`, `steps[]` (abhi khali) |
| POST /tasks/{id}/cancel | | 200 Task (status `cancelled`) + `task_cancelled` event |
| POST /tasks/{id}/retry | optional `{"budget_usd": 1.0}` (0 se bara, <= 20; sirf barh sakta hai) | 202 Task (status `queued`) + `task_retry_requested` event. Complete steps bache rehte hain |

| Code | Status | Kab |
|---|---|---|
| TASK_NOT_FOUND | 404 | id maujood nahi ya kisi aur user ka hai |
| TASK_ALREADY_FINISHED | 409 | completed/failed/cancelled task cancel karna (atomic UPDATE, race mein bhi ek hi jeetta hai) |
| TASK_NOT_RETRYABLE | 409 | task `failed` nahi hai (race mein bhi sirf ek retry jeetta hai) |
| TOO_MANY_ACTIVE_TASKS | 429 | active tasks `AIW_MAX_ACTIVE_TASKS_PER_USER` (default 10) tak pahunch gaye |

| GET /tasks/{id} (Day 8) | | Ab `usage: {calls, input_tokens, output_tokens, cost_usd}` bhi (sirf is task ki AI calls; calls na hon to sab 0). `result` mein demo task ke liye `summary` (AI ne request ek jumle mein dohrayi) aur `llm {provider, model, tokens, cost_usd}` aa sakte hain |
| GET /tasks/{id}/events | `?after=<last event id>` (optional) | 200 `{items:[{id, type, message, created_at}]}`, purana pehle (max 200). Doosre ka task 404. Ab har event mein `step_id` bhi (step ka event ho to, warna null). Frontend isay sirf fallback (polling) aur reconnect ke baad catch-up ke liye use karta hai |
| GET /tasks/{id}/stream (Day 13) | `?after=<event id>` ya header `Last-Event-ID` | `200 text/event-stream`. Messages: `task_event` (SSE `id` = event id; data `{id, type, message, created_at, step_id}`), `progress` (`{status, steps:[{id, status}]}`, sirf badalne par), `end` (`{status}`; task khatam ya `missing`), `reconnect` (5 minute baad, client Last-Event-ID se dobara jore), `error` (`{code:"STREAM_ERROR"}`), `: ping` keep-alive, aur shuru mein `retry: 3000`. Delivery at-least-once: client event `id` se duplicate hataye. Doosre ka task 404 (stream shuru hone se pehle). Ek user ki 5 se zyada streams par 429 `TOO_MANY_STREAMS`. Settings: `AIW_STREAM_*`, `AIW_MAX_STREAMS_PER_USER` |

Event types: `task_created`, `task_claimed`, `task_started`, `task_progress`, `plan_created`, `step_started`, `step_completed`, `step_failed`, `step_skipped`, `task_completed`, `task_retry_scheduled`, `task_failed`, `task_cancelled`. `payload` API se bahar nahi jata (internal).

| GET /tasks/{id} (Day 9) | | `plan` ab `{goal, deliverable, success_criteria[], steps[{id, agent, instruction, depends_on[], expected_output}], source}` (`source`: `rules` ya `llm:<model>`), warna `null`. `steps[]` ab bharta hai: `{id, step_key, agent, instruction, depends_on[], status}`, plan ke order mein. Steps abhi `pending` rehte hain (agents nahi) |

Worker (`python -m app.worker`) task ko `queued -> planning -> running -> completed/failed` tak le jata hai. Day 9 se Manager handler plan banata aur save karta hai; result `{"demo": true, "message": "Plan created. Agents are not connected yet, so the steps were not executed.", "steps": n, "plan_source": ...}`. Plan na ban sake to task `failed` (result mein `error`).

| GET /tasks/{id} (Day 12) | | Content step ka `output`: `{simulated, title, body (Markdown), citations[], sources[{id, title, url, snippet}], revisions, qa{verdict, score, issues[{severity, text}]}, qa_reviews[{revision_no, verdict, score, issues[]}], needs_review}`. Task result mein `needs_review` (kitne steps QA pass nahi kar sake) |

| GET /tasks/{id} (Day 11) | | `steps[]` mein ab `output` (agent ka natija, warna `null`) aur `error` (failed/skipped ki wajah) bhi hain; sirf task ke malik ko milte hain. Research step ka `output`: `{simulated, queries[], summary, findings[{claim, sources[]}], gaps[], sources[{id, title, url, snippet}]}`. Result mein `real_steps`, `simulated_steps`; `demo` sirf tab `true` jab koi step simulated ho |

| GET /tasks/{id} (Day 10) | | `steps[].status` ab `pending -> running -> completed/failed` ya `skipped` tak chalta hai. Demo task ka result: `{demo, steps, plan_source, simulated_steps, max_parallel_steps, message}`; steps simulated hain (koi asli agent nahi), is liye UI "Simulated" dikhata hai. Koi step fail ho to task `failed`, result mein `error` (jaise "1 step failed and 1 could not run.") |

Baqi endpoints (`/input`, `/plan/approve`, `/retry`, `/events`, `/logs`, `/reports`) ooper table mein planned hain, abhi nahi bane.

### Files (Day 14)

| Call | Body | Response |
|---|---|---|
| POST /files | `{filename (<=200, .csv), content (CSV text, <=2 MB)}` | `201 {id, filename, size_bytes, rows, columns:[{name, type: number/date/text}]}`. Errors: 415 `FILE_TYPE_NOT_ALLOWED`, 413 `FILE_TOO_LARGE`, 422 `FILE_INVALID` (saaf wajah, file ka content error mein nahi), 429 `TOO_MANY_FILES` |
| DELETE /files/{id} | | `204`; doosre ki file 404; task se juri file 409 `FILE_IN_USE` |

`GET /tasks/{id}` ab `file: {id, filename, size_bytes} | null` deta hai; step `output` mein data analyst ka natija (dataset, columns, facts, insights, charts, notes).

**Step output (Day 15).** `seo` step: `{simulated, target: html|markdown, score, title, issues[{id, severity: error|warning|info, message, fix}], stats, keywords[{term, count}], suggested_keywords[], suggestions{title, meta_description}, notes[], suggestion_source: rules|llm:<model>}`. `developer` step: `{simulated: false, files[{path, language, purpose, content, check{status: passed|failed|unchecked, tool, errors[]}}], notes, repaired, all_checked_ok, needs_review, problems[]}`. Koi naya endpoint nahi.

### Approvals aur delivery (Day 17)

- `POST /tasks` mein optional `delivery`: `{"channel": "email", "to": "me@x.com"}` ya `{"channel": "webhook"}` (webhook ke saath `to` mana hai, URL server config se aata hai). Channel server par configured na ho to `422 DELIVERY_NOT_CONFIGURED`.
- `GET /delivery/options` -> `{email, webhook, email_default}`. UI sirf configured channels dikhati hai.
- `GET /approvals?status=pending|decided|all&limit=` -> `{items: [...]}`. Har item: `id, task_id, task_title, channel, to, subject, body, sample, status (pending|approved|rejected), delivery_status (none|queued|sending|sent|failed), delivery_error, created_at, decided_at`.
- `POST /approvals/{id}/approve` -> approved + delivery queued. `/reject` -> kuch nahi bheja jata. Dono par task `completed`. Pehle se decide ho chuki ho to `409 APPROVAL_ALREADY_DECIDED`.
- `POST /approvals/{id}/resend` -> sirf approved + failed par; warna `409 APPROVAL_NOT_RESENDABLE`.
- Dusre user ki approval har jagah `404 APPROVAL_NOT_FOUND`. Task `waiting_approval` mein rehta hai jab tak faisla na ho.
- Webhook receiver ke liye: header `X-AIW-Signature: sha256=<HMAC-SHA256(secret, timestamp + "." + body)>`, `X-AIW-Timestamp`, `X-AIW-Event-Id` (approval id, duplicate pehchanne ke liye). `app.delivery.senders.verify_signature` 5 minute se purane timestamp ko rad karta hai.

### Report download (Day 18)

- `GET /tasks/{id}/report?format=pdf|docx` (default pdf). Jawab seedhi file hai: `Content-Type` application/pdf ya Word, `Content-Disposition: attachment; filename="<slug>-<YYYYMMDD>.<ext>"`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`.
- `409 REPORT_NOT_READY` jab tak task `completed`, `needs_review` ya `waiting_approval` na ho. `404` dusre user ke task par. `422 REPORT_FORMAT_INVALID` agar format pdf/docx na ho.
- Report har dafa saved result se banti hai; koi file disk par nahi rakhi jati.

### Usage aur Memory (Day 19)

- `GET /usage/summary?days=1..90` (default 30): `totals` (cost_usd, calls, tasks_with_usage, input_tokens, output_tokens), `by_day` (har din, khali din 0), `by_model`, `by_agent` (share = percent), `tasks` (total, by_status). Sirf apna data.
- `GET /memories`: `items` (naye pehle), `limit` (50), `max_content` (500), `kinds`.
- `POST /memories` `{kind: "preference"|"note", content}`: `201`. `422 MEMORY_INVALID` / `MEMORY_TOO_LONG`, `409 MEMORY_LIMIT`.
- `DELETE /memories/{id}`: `204`; dusre user ka note `404 MEMORY_NOT_FOUND`.

### Rate limit aur safety jawab (Day 20)

- `429 RATE_LIMITED` + `Retry-After: <seconds>`: ek IP ne hadd paar ki. Hadein: login 10/min aur 60/ghanta, register 5/ghanta, refresh 60/min, tasks (create, cancel, retry) 20/min, report 20/min, upload 20/min, memories 30/min, approvals 30/min, stream 60/min, health 120/min, baaqi sab 600/min.
- `413 PAYLOAD_TOO_LARGE`: JSON body `AIW_MAX_BODY_BYTES` se bari. `400 BAD_REQUEST`: ghalat `Content-Length`.
- `403 FORBIDDEN_ORIGIN`: `/auth/refresh` ya `/auth/logout` par Origin hamare frontend ka nahi.
- Har jawab par security headers; CORS sirf GET, POST, DELETE, OPTIONS aur `Authorization`, `Content-Type`, `Accept`, `Last-Event-ID`, `X-Request-ID` headers.
