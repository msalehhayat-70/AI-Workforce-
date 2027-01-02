# Setup Guide

Abhi sirf documents hain, chalane wala code Day 2 se aayega.

## Pehle se install karein
- Git
- Python 3.11 ya naya
- Node.js 20 ya naya
- Docker Desktop
- VS Code (optional)

## Aaj: documents GitHub par daalna

1. GitHub par naya repository banayein: `ai-workforce` (README ke baghair).
2. Zip extract karein aur `ai-workforce` folder mein terminal kholein.
3. Chalayein:

```bash
git init
git add .
git commit -m "docs: add architecture and development plan"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/ai-workforce.git
git push -u origin main
```

## Agle din
Nayi zip ki files usi folder mein copy karein (replace allow karein), phir:

```bash
git status
git add .
git commit -m "feat: <us din ka kaam>"
git push
```

Commit se pehle `git status` dekhein: `.env` ya API key list mein nahi honi chahiye.

## Backend chalana (Day 2 se)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate     Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
pytest                      # 8 tests pass hone chahiye
uvicorn app.main:app --reload
```

Browser mein kholein: http://localhost:8000/api/v1/health aur http://localhost:8000/docs

## Database (Day 3 se)

Project root (`ai-workforce/`) se:

```bash
docker compose up -d db
docker compose ps                      # db "healthy" dikhna chahiye
cd backend
pip install -r requirements.txt        # naye packages (sqlalchemy, alembic, psycopg)
alembic upgrade head                   # 12 tables ban jayengi
cd ..
```

Schema ke 17 checks (database ganda nahi hota, end par ROLLBACK):

```bash
# Mac/Linux / Git Bash
docker compose exec -T db psql -U aiw -d aiw -v ON_ERROR_STOP=1 < backend/tests/schema_checks.sql

# Windows PowerShell
Get-Content backend\tests\schema_checks.sql | docker compose exec -T db psql -U aiw -d aiw -v ON_ERROR_STOP=1
```

Aakhir mein `ALL SCHEMA CHECKS PASSED (17 checks)` dikhna chahiye. Phir migration undo/redo test:

```bash
cd backend
alembic downgrade base
alembic upgrade head
pytest
```

Server chala kar http://localhost:8000/api/v1/health/db kholein: `{"status":"ok","database":"up"}` aana chahiye. `docker compose stop db` ke baad yehi URL 503 dena chahiye.

## Auth (Day 4 se)

```bash
cd backend
pip install -r requirements.txt     # naye packages: argon2-cffi, pyjwt
pytest                              # test_auth_api.py ke liye db chalta hona chahiye (docker compose up -d db) aur alembic upgrade head
```

Manual check (server chala kar, http://localhost:8000/docs par "Authorize" ya curl):

```bash
curl -X POST http://localhost:8000/api/v1/auth/register -H "Content-Type: application/json" \
  -d '{"email":"me@example.com","password":"correct horse battery","name":"Me"}'
```

Production ke liye `AIW_JWT_SECRET` zaroor set karein (`.env.example` mein tareeqa likha hai).

## Frontend (Day 5 se)

Do terminal chahiye. Pehle backend (`backend/` mein `uvicorn app.main:app --reload`, aur Postgres chalta ho), phir:

```bash
cd frontend
npm install
npm test          # 10 API-client tests
npm run build     # type-check + production build
npm run dev       # http://localhost:5173
```

`http://localhost:5173` kholein: login page aana chahiye. "Create an account" se account banayein, phir Overview par API aur Database dono "Running / Connected" dikhne chahiye. Page reload karne par login barqarar rehna chahiye; "Sign out" ke baad dobara login page.

Dev mein Vite `/api` requests ko `http://localhost:8000` par forward karta hai (`vite.config.ts`), is liye CORS ya cookie ki settings badalne ki zaroorat nahi. Pehli `npm install` ke baad `package-lock.json` ko Git mein commit karein.

## Tasks (Day 6 se)

```bash
cd backend && pytest tests/test_tasks_api.py -v     # Postgres + alembic upgrade head chahiye
cd ../frontend && npm test                           # ab 21 tests
```

Browser mein: register karein -> "Account created" animation -> sign in page (email pehle se bhara hua) -> sign in -> **New task** se task banayein -> **History** mein dekhein, filter/search karein -> task kholein aur "Cancel task" try karein. Do alag accounts se check karein ke ek ka task doosre ko nahi dikhta. Task "Queued" hi rahega: agents Day 8+ mein judte hain.

Naya setting: `AIW_MAX_ACTIVE_TASKS_PER_USER` (default 10).

## Worker (Day 7 se)

Naye terminal mein (Postgres chalta ho, `alembic upgrade head` ho chuka ho):

```bash
cd backend
python -m app.worker        # Manager handler: plan banata, save karta aur graph ki tarah (simulated) chalata hai, phir demo result ke saath completed
```

Ek se zyada worker alag terminals mein chala kar dekhein: har task sirf ek worker uthata hai. Browser mein New task banayein aur task ka page khula rakhein: status Queued -> Planning -> Running -> Completed apne aap badalta hai aur "Activity" mein har step aata hai. Result "Demo result" kehlata hai kyunke abhi koi asli AI agent nahi chalta. Worker ko Ctrl+C se band karein: maujooda task khatam kar ke ruk jata hai.

Live stream (Day 13): koi nayi zaroorat nahi, defaults theek hain (`AIW_STREAM_POLL_SECONDS=1`, `AIW_STREAM_HEARTBEAT_SECONDS=15`, `AIW_STREAM_MAX_SECONDS=300`, `AIW_MAX_STREAMS_PER_USER=5`). Local check: uvicorn, `python -m app.worker`, `npm run dev` teeno chalayein, task banayein; task page par "Live" badge aur browser dev tools ke Network tab mein `/stream` request EventStream ki tarah khuli dikhni chahiye. Production mein nginx ke peeche `proxy_buffering off;` (aur `proxy_read_timeout` 60s se zyada) lagayein, warna stream atak kar aati hai aur page polling par chala jata hai. Gunicorn/uvicorn ke kayi workers hon to `AIW_MAX_STREAMS_PER_USER` har worker ke liye alag ginta hai.

Uploads (Day 14): `AIW_UPLOAD_DIR` (default `./uploads`) wo folder hai jahan CSV files rakhi jati hain. **API aur worker dono ko ye ek hi folder dikhna chahiye** (Docker mein shared volume). Behind nginx: `client_max_body_size 4m;` (JSON mein 2 MB CSV thori badi ho jati hai). `AIW_MAX_UPLOAD_BYTES` (2 MB) aur `AIW_MAX_UNATTACHED_FILES` (5). Test: `pytest tests/test_files_api.py` ko asal Postgres chahiye, warna skip hota hai.

Worker ki settings (sab optional, `.env` mein): `AIW_WORKER_POLL_SECONDS` (2), `AIW_WORKER_LEASE_SECONDS` (60), `AIW_WORKER_MAX_ATTEMPTS` (3), `AIW_WORKER_DEMO_STEP_SECONDS` (1, ek simulated step ka waqt), `AIW_WORKER_MAX_PARALLEL_STEPS` (3, ek task ke kitne independent steps ek saath chalen). Writer + QA (Day 12): koi nayi setting nahi. Content step asli LLM par chalta hai to har draft ke liye 2 model calls (likhna + review), aur har revision par 2 aur (max 2 revisions); sab task budget mein ginti hain. Asli test: Tavily aur asli LLM lagayein, phir "Research solar panel prices and write a short blog post" jaisa task; draft ke neeche QA badge dekhein, aur `SELECT * FROM qa_reviews` chalayein. Search (Research agent): `AIW_SEARCH_PROVIDER` (`fake` default: offline namoona data; `tavily`: asli search), `AIW_TAVILY_API_KEY` (tavily.com par free account se key), `AIW_SEARCH_RESULTS_PER_QUERY` (5), `AIW_SEARCH_TIMEOUT_SECONDS` (20). Asli research ke liye `AIW_SEARCH_PROVIDER=tavily`, tavily key, aur asli LLM (`AIW_LLM_PROVIDER` + key + model + price, upar "LLM gateway" dekhein) lagayein; phir task page par Research step ke neeche "Research findings" aur sources dekhein. `tavily` par key na ho to worker shuru hi nahi hota. Client ka private data free tier par mat bhejein. Day 10 se worker plan banane ke baad steps chalata hai: Activity mein `Step s1 (research) started.` jaisi lines dekhein; independent steps (jaise research aur data analyst) ek saath shuru hote hain.

### Worker tests (alag test database)

Queue poori `tasks` table par chalti hai, is liye `test_worker_queue.py` aap ke dev database par kabhi nahi chalta; sirf alag database par (wahan har test se pehle `TRUNCATE users, tasks CASCADE` hota hai, **dev database ka URL yahan mat dena**):

```bash
docker compose exec db psql -U aiw -d postgres -c "CREATE DATABASE aiw_test"
cd backend
# Mac/Linux / Git Bash
export AIW_DATABASE_URL=postgresql+psycopg://aiw:aiw_dev_password@localhost:5432/aiw_test
alembic upgrade head
export AIW_TEST_DATABASE_URL=$AIW_DATABASE_URL
pytest tests/test_worker_queue.py -v
# Windows PowerShell: $env:AIW_DATABASE_URL="..." ; alembic upgrade head ; $env:AIW_TEST_DATABASE_URL=$env:AIW_DATABASE_URL
```

Baqi tests (`pytest`) ke liye `AIW_DATABASE_URL` wapas dev database par karein (ya naya terminal kholein). `AIW_TEST_DATABASE_URL` set na ho to worker DB tests skip ho jate hain.

## LLM gateway (Day 8 se)

Default `AIW_LLM_PROVIDER=fake`: koi key, network ya paisa nahi. `python -m app.worker` ab demo task mein ek nakli AI call karta hai; task page par "AI usage" (calls, tokens, $0.00) aur "AI restatement" nazar aata hai.

### Asli AI se check (optional, thora paisa lag sakta hai)

1. Provider ke official page se model ka naam aur price (USD per million tokens, input aur output) dekhein. Free tiers par aap ka data provider use kar sakta hai: **client ka private data mat bhejein**.
2. `backend/.env` mein (key kabhi chat ya Git mein nahi):

```bash
AIW_LLM_PROVIDER=gemini                      # ya anthropic
AIW_LLM_MODEL=<model name>
AIW_GEMINI_API_KEY=<key>                     # anthropic ke liye AIW_ANTHROPIC_API_KEY
AIW_LLM_PRICES={"<model name>": [<input>, <output>]}
```

3. Database ke baghair jaanch (ek chhoti call):

```bash
cd backend
python -m app.llm
# OK  provider=gemini model=... answer='ready' tokens_in=... cost_usd=... latency_ms=...
```

Galat key, model ya price ho to saaf message milta hai (`NOT CONFIGURED: ...` ya `FAILED: ...`). Phir `python -m app.worker` chalayein aur New task banayein: AI usage mein asli tokens aur cost dikhega. Task ka budget (New task page par, default $0.50) khatam ho jaye to task "failed" hota hai ("reached its budget limit").

Worker ki naye settings: `AIW_LLM_PROVIDER`, `AIW_LLM_MODEL`, `AIW_LLM_PRICES`, `AIW_LLM_TIMEOUT_SECONDS`, `AIW_LLM_MAX_ATTEMPTS`, `AIW_LLM_BACKOFF_BASE_SECONDS`, `AIW_GEMINI_API_KEY`, `AIW_ANTHROPIC_API_KEY`. Example `backend/.env.example` mein hai.

## API keys
- Gemini: Google AI Studio
- Tavily: tavily.com

Keys chat mein paste mat karein; sirf apni local `.env` file mein rakhein.

## SEO aur Developer agents (Day 15)
Koi nayi setting nahi. **SEO** hamesha chalta hai (audit code mein hai). **Developer** sirf asli LLM provider par chalta hai (`AIW_LLM_PROVIDER=gemini` ya `anthropic` aur key); `fake` par uska step simulated rehta hai. JavaScript files ka syntax check `node` use karta hai agar worker wali machine par installed ho (`node --version`); warna bracket check hota hai aur result mein likha hota hai. Generated code kabhi chalaya nahi jata.

## Reliability (Day 16)
Pehle `cd backend && alembic upgrade head` (migration 0002: `tasks.attempt_base`). Naye column ke baghair worker claim par error dega. Resume/retry ke liye koi nayi setting nahi: crash ke baad worker dobara chalao aur wo wahin se aage barhega; failed task par page ka "Retry this task" button use karo.

## Approvals aur delivery (Day 17)

Pehle `cd backend && alembic upgrade head` (migration 0003). Delivery band rehti hai jab tak `.env` mein kuch na bharein; tab New task par section nazar hi nahi aata.

Email ke liye `AIW_SMTP_HOST`, `AIW_SMTP_PORT`, `AIW_SMTP_SECURITY` (starttls/ssl/none), `AIW_SMTP_USERNAME`, `AIW_SMTP_PASSWORD`, `AIW_SMTP_FROM`. Gmail mein app password chahiye. Webhook ke liye `AIW_DELIVERY_WEBHOOK_URL` (https) aur `AIW_DELIVERY_WEBHOOK_SECRET` (kam az kam 16 characters). Development mein `http://localhost` ke liye `AIW_DELIVERY_ALLOW_INSECURE_LOCALHOST=true`. Password/secret sirf `.env` mein, Git mein kabhi nahi. `.env` badalne ke baad backend aur worker dono restart karein.

Asli check: ek task banayen, "Email it to me" chunen, task khatam hone par **Approvals** kholen, message parhen, **Approve and send** dabayen. Status Queued, phir Sent ho. Reject karne par kuch nahi jata.

## Reports (Day 18)

`pip install -r requirements.txt` dobara chalayen (naye packages: `reportlab`, `python-docx`) aur backend restart karein. Koi migration nahi. PDF mein Latin/Greek/Cyrillic ke liye DejaVu font chahiye: Linux par `sudo apt install fonts-dejavu-core`; Windows/Mac par font folders khud dhoondhe jate hain, warna `AIW_REPORT_FONT_DIR` mein `DejaVuSans.ttf`, `DejaVuSans-Bold.ttf`, `DejaVuSansMono.ttf` wala folder dein. Urdu/Arabic/Chinese ke liye Word report download karein.

Check: ek task khatam hone dein, task page par **Download PDF** aur **Download Word** dabayen. Dono files khulni chahiye aur request, sources aur numbers dikhane chahiye.

## Dashboard (Day 19)

Koi migration ya naya package nahi. Backend restart karein (naye routes `/usage/summary`, `/memories`). Check: Overview par tiles dikhen; **Usage** mein range badal kar dekhen (real AI key ke baghair sab $0.00 hoga, yeh theek hai); **Memory** mein note add/delete karen; New task par koi template dabayen.

## Hardening (Day 20)

Koi migration ya naya package nahi. Backend restart karein. `.env` mein (zaroorat ho to): `AIW_TRUSTED_PROXY_COUNT` (reverse proxy ke peeche), `AIW_MAX_BODY_BYTES`. Tests ke liye `tests/conftest.py` rate limit band karta hai.

Check: `pytest tests/test_ratelimit.py tests/test_security_middleware.py tests/test_security_static.py`. Backend chalta ho to `curl -i http://localhost:8000/api/v1/health` mein `x-content-type-options` aur `content-security-policy` dikhen, aur login ko 12 dafa ghalat password se bulayen: 11wi par `429` aur `Retry-After`. Poori fehrist `docs/SECURITY.md` mein.

## Docker se poora stack (Day 21)

```bash
cp .env.example .env          # phir AIW_JWT_SECRET bharein: python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose --profile app up -d --build
python scripts/demo.py        # sab OK dikhna chahiye
```

http://localhost:8080. Development ka purana tareeqa (`docker compose up -d db` + uvicorn + npm run dev) waise hi chalta hai. Production aur CI: `docs/DEPLOYMENT.md`. Naya package koi nahi; `httpx` ab runtime requirements mein hai.
