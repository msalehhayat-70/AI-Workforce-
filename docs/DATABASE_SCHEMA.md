# Database Schema (PostgreSQL)

```mermaid
erDiagram
    users ||--o{ refresh_tokens : has
    users ||--o{ tasks : creates
    users ||--o{ memories : owns
    users ||--o{ files : uploads
    tasks ||--o{ task_steps : contains
    tasks ||--o{ events : logs
    tasks ||--o{ approvals : requires
    tasks ||--o{ reports : produces
    tasks ||--o{ files : attaches
    tasks ||--o{ llm_usage : costs
    task_steps ||--o{ qa_reviews : reviewed_by
    task_steps ||--o{ tool_calls : uses
```

## LLM usage semantics (Day 8)

`llm_usage` mein har **kamyab** LLM call ek row hai (naakaam calls record nahi hotin, un ka koi cost nahi). `cost_usd numeric(12,6)`: gateway khud 6 decimals par upar round karta hai (database sirf nazdeek round karta, jo kam ginta). Task ka kharcha = `SUM(cost_usd)` us task ki rows ka; budget guard isi ka `tasks.budget_usd` se muqabla karta hai. `step_id` step delete hone par NULL ho jata hai lekin row (paisa) rehti hai. Task delete hone par usage bhi delete (CASCADE).

## Queue semantics (Day 7)

`tasks` hi queue hai (alag queue table nahi):

| Column | Queue mein kaam |
|---|---|
| status | `queued` = intezar mein. `planning`/`running` = worker ke paas. Baqi statuses worker ko nahi chhoote |
| locked_until | Lease. NULL jab koi worker nahi rakhta. `planning`/`running` ke saath past mein ho to worker mara hua maana jata hai |
| attempts | Kitni dafa claim hua. Saath hi **fencing token**: worker ke har update mein `attempts = <uski value>` |
| attempt_base | (Day 16, migration 0002) `attempts` ka wo hissa jo pichhle rounds ka tha. Is round ki koshishein = `attempts - attempt_base`. Retry par `attempt_base = attempts` hota hai; `attempts` kabhi reset nahi hota (fencing token peeche nahi jata) |
| delivery | (Day 17, migration 0003) jsonb: `{"channel": "email", "to": ...}` ya `{"channel": "webhook"}` ya NULL. Natija bhejna sirf approval ke baad |
| created_at | Claim order: sabse purana pehle |

Index `ix_tasks_queue` (partial, `status = 'queued'`) hai. Claim query mein lease-expiry ka `OR` hai, is liye Postgres bitmap scan + chhota sort karta hai (20,000 tasks, 400 queued par check kiya); bohat bade tables par yeh query behtar karni hogi (Day 16/20).

Har state tabdeeli ke saath `events` mein ek row ek hi transaction mein likhi jati hai: `task_created`, `task_claimed`, `task_started`, `task_progress`, `task_completed`, `task_retry_scheduled`, `task_failed`, `task_cancelled`.

Har table mein `id uuid` primary key aur `created_at timestamptz` hoga (`events.id` bigserial, taake order pakka rahe).

| Table | Important columns |
|---|---|
| users | email (unique), password_hash, name, role, is_active |
| refresh_tokens | user_id FK, token_hash, expires_at, revoked_at |
| tasks | user_id FK, title, request, status, plan jsonb, result jsonb, budget_usd, locked_until, attempts, completed_at |
| task_steps | (Day 9 se Manager bharta hai: har plan step ek row, `step_key` = plan ka id, `agent` plannable 5 mein se, `depends_on` = step ids ka jsonb array, status `pending` jab tak agents nahi; retry par purani rows delete ho kar dobara banti hain; Day 10 se status chalta hai: `pending -> running` (started_at) `-> completed` (output, finished_at) / `failed` (error) ya `pending -> skipped` (error = wajah); parallel steps alag rows hain, is liye ek dusre ko block nahi karte; Day 11 se `output` mein agent ka natija (research: summary/findings/sources, ~10KB se kam) aur `error` mein saaf wajah jaati hai, API dono dikhati hai; created_at = insert order) task_id FK, step_key, agent, instruction, depends_on jsonb, status, output jsonb, retry_count, error, started_at, finished_at |
| events | task_id FK, step_id FK null, type, message, payload jsonb (Day 13: `step_id` API aur live stream se bhi bahar aata hai; stream `events(task_id, id)` index se padhti hai aur pichhle 10 second dobara, late-commit race ke liye) |
| llm_usage | task_id FK, step_id FK, provider, model, input_tokens, output_tokens, cost_usd numeric, latency_ms |
| tool_calls | step_id FK, tool_name, input jsonb, output_summary, status, latency_ms |
| qa_reviews | (Day 12 se bharti hai: content step ke har review ki ek row, usi transaction mein jis mein step `completed` hota hai; `revision_no` 0 = pehla draft; ghalat verdict/score/revision CHECK se reject, aur app pehle hi aisi rows chhod deta hai; step delete (re-plan) par CASCADE) | step_id FK, verdict, score, issues jsonb, revision_no |
| approvals | task_id FK, action_type, payload jsonb, status, decided_by FK users, decided_at. (Day 17, migration 0003) `delivery_status` none/queued/sending/sent/failed, `delivery_attempts`, `deliver_after`, `locked_until`, `delivered_at`, `delivery_error`. UNIQUE (task_id, action_type) |
| reports | task_id FK, format, path, version |
| files | user_id FK, task_id FK null, filename, mime, size_bytes, path (Day 14: use hota hai. `path` sirf server ka `{uuid}.csv`, `task_id` atomic UPDATE se judta hai; task ya user delete par row cascade se jati hai, disk ki file app code hatata hai) |
| memories | user_id FK, kind, content, source_task_id FK tasks null |

Constraints aur indexes:
- `unique(task_id, step_key)` on task_steps
- index `tasks(user_id, created_at)`, `tasks(status, locked_until)`, `events(task_id, id)`, `llm_usage(task_id)`
- Task delete par child rows cascade; uploaded files app code disk se bhi hataye.

## Implementation notes (Day 3)

- **SQL-first migration:** asal DDL `backend/alembic/sql/0001_initial_up.sql` mein hai (aur undo `_down.sql`). Alembic migration `0001_initial` unhein chalati hai. Fayda: yahi SQL seedha Postgres par test ho sakti hai. `models.py` isay mirror karta hai; `test_schema_parity.py` table/column drift pakarta hai. Aage ki migrations autogenerate se bhi ban sakti hain.
- `users.email`: unique index `lower(email)` par, yani `Ali@x.com` aur `ali@X.com` ek hi user.
- Queue index `ix_tasks_queue` (`created_at` where `status = 'queued'`) worker ki `FOR UPDATE SKIP LOCKED` query ke liye.
- Allowed values (CHECK constraints): task status (9, upar ki list), step status `pending|running|completed|failed|skipped`, agent `manager|research|data_analyst|content|seo|developer|qa`, role `user|admin`, QA verdict `pass|fail`, approval status `pending|approved|rejected`, report format `pdf|docx`, tool call status `ok|error`.
- Delete rules: user/task delete par children cascade. `events.step_id`, `llm_usage.step_id`, `approvals.decided_by`, `memories.source_task_id` delete par `NULL` ho jate hain (history bachi rehti hai).
- `tests/schema_checks.sql` in sab rules ko check karta hai.

LangGraph checkpointer apni tables khud banata hai. Schema changes Alembic migrations se honge.

## Approvals aur delivery semantics (Day 17)

- **Guard 3:** `ck_approvals_delivery_needs_approval CHECK (delivery_status = 'none' OR status = 'approved')`. Pending ya rejected row par queued/sending/sent/failed ho hi nahi sakta, chahe code mein ghalti ho.
- Task khatam hone par ek fenced statement (`COMPLETE_WITH_APPROVAL`): delivery chuni ho aur bhejne layak cheez ho to task `waiting_approval` + pending approval; warna `completed`. `ON CONFLICT (task_id, action_type) DO NOTHING` se dobara chalne par duplicate approval nahi banti.
- `DECIDE`: sirf maalik, sirf pending, ek hi dafa. Approve par `delivery_status='queued'`, `deliver_after=now()`.
- `CLAIM_DELIVERY`: sirf `status='approved' AND delivery_status='queued' AND deliver_after <= now()`, `SKIP LOCKED`, `attempts+1`, lease.
- `FAIL_STALE`: `sending` + lease khatam = `failed` "not known whether delivered". Khud dobara nahi bheja jata (double mail ka khatra); user `Send again` dabata hai.
- `MARK_FAILED(retry_in_seconds)`: retry_in diya ho to `queued` + backoff, NULL ho to final `failed`.

## Reports (Day 18)

`reports` table (format pdf/docx, path, version) abhi **istemal nahi hoti**: report `GET /tasks/{id}/report` par saved `tasks` aur `task_steps` se on demand banti hai aur kuch store nahi hota. Table is liye rakhi gayi hai ke agar baad mein versioned/stored reports chahiye hon to migration ke baghair jagah ho.

## Usage aur memory (Day 19)

Koi nayi table ya migration nahi. Usage `llm_usage` (+ `tasks.user_id`, `task_steps.agent`) se roz/model/agent ke hisaab se jama hota hai. `memories` table ab istemal hoti hai: `kind` (preference/note), `content` (500 tak), cap 50 per user. Cap `pg_advisory_xact_lock` + capped INSERT se lagti hai, taake ek saath kai requests bhi cap na tod sakein. `memories.source_task_id` abhi hamesha NULL hai (agents notes nahi likhte).

## Hardening (Day 20)

Database mein koi tabdeeli nahi, koi migration nahi. Rate limit ki ginti process ki memory mein hai (database mein nahi), is liye restart par saaf hoti hai.
