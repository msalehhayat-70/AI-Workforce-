# AI Virtual Workforce: Architecture

Status: **Approved, implementation in progress** (Day 8 of 21 done: foundation, database, auth, frontend base, tasks, queue + worker, LLM gateway). Agents aur LangGraph abhi baqi hain.

## 1. System overview

User business task likhta hai. Manager Agent plan banata hai, zaroori agents chunta hai, unka kaam chalata hai, QA se verify karwata hai aur final report deta hai.

| Layer | Technology | Kaam |
|---|---|---|
| Frontend | React, Vite, TypeScript, plain CSS (design tokens). React Flow aur TanStack Query tab add honge jab zaroorat ho (Day 13) | Dashboard aur live workflow |
| API | FastAPI, Pydantic | Auth, tasks, approvals, reports |
| Worker | Python process | Lambe agent runs |
| Orchestration | LangGraph | Plan, delegation, parallel run, pause/resume |
| LLM Gateway | Apni choti Python layer | Provider switch, retry, cost log |
| Database | PostgreSQL | Data, job queue, checkpoints |
| Files | Local disk, baad mein S3-compatible | Uploads aur reports |
| Delivery | Apna Python code (`smtplib`, `httpx`) | Approved result email aur HMAC-signed webhook se bhejna. n8n use nahi hota |

## 2. Architecture diagram

```mermaid
flowchart TB
    U[User] --> FE[React Dashboard]
    FE -->|REST| API[FastAPI]
    API -->|SSE live events| FE
    API --> DB[(PostgreSQL)]
    W[Worker] -->|job uthata hai| DB
    W --> G[LangGraph Orchestrator]
    G --> M[Manager Agent]
    M --> R[Research]
    M --> D[Data Analyst]
    M --> C[Content Writer]
    M --> S[SEO]
    M --> V[Developer]
    R --> Q[QA Agent]
    D --> Q
    C --> Q
    S --> Q
    V --> Q
    Q -->|fail: feedback| M
    Q -->|pass| REP[Report Builder PDF/DOCX]
    G --> LLM[LLM Gateway]
    G --> T[Tool Registry]
    T --> EXT[Web search, fetch, files]
    API -->|approval ke baad| N[Delivery: email, signed webhook]
    G --> DB
    REP --> FS[(File Storage)]
```

## 3. Important decisions (aasan zubaan mein)

1. **API aur Worker alag.** Agent run kai minute le sakta hai. Agar API ke andar chale to request timeout hogi. API sirf job database mein likhta hai, Worker usay uthata hai.
2. **Postgres hi queue hai** (`FOR UPDATE SKIP LOCKED`). Shuru mein Redis/Celery ki zaroorat nahi. Kam services, aasan deploy.
3. **LangGraph.** Workflow ek graph hai. State save hoti hai (Postgres checkpointer), is liye human approval par ruk kar wahin se dobara chal sakta hai.
4. **LLM Gateway.** Koi agent seedha provider ko call nahi karta. Provider badalna ho to sirf `.env` badlega, aur har call ka cost ek jagah record hoga.
5. **Structured outputs.** Har agent Pydantic schema mein jawab deta hai, taake agla agent free text parse na kare.
6. **SSE, WebSocket nahi.** Live status sirf server se browser ki taraf jata hai. SSE simple hai.
7. **Modular monolith.** Microservices portfolio project mein bina faida complexity hain.
8. **Frontend Day 5 faisla:** Tailwind/shadcn ki jagah plain CSS (CSS variables se light/dark theme). Wajah: kam dependencies, aur poora UI hum asal browser mein test kar sakte hain. Router bhi apna chhota History-API router hai (`src/lib/router.tsx`); zaroorat par react-router se badla ja sakta hai. Access token sirf memory mein, refresh httpOnly cookie mein; dev mein Vite proxy `/api` ko backend tak bhejta hai, is liye cookie same-origin rehti hai.
9. **Queue ki tafseel (Day 7).** `app/worker/sql.py` mein poori SQL. (a) *Claim:* `FOR UPDATE SKIP LOCKED`, is liye do workers ek task nahi uthate. (b) *Lease:* claim par `locked_until` aage set hota hai aur worker kaam ke dauran barhata rehta hai; worker mar jaye to lease khatam hone par koi aur task utha leta hai. (c) *Fencing:* har claim `tasks.attempts` barhata hai aur worker ke har update mein `attempts = <meri value>` lagta hai. Agar task kisi aur ne dobara claim kar liya ya user ne cancel kar diya, to purane worker ke updates 0 rows badalte hain aur wo ruk jata hai: is liye alag `locked_by` column ya migration ki zaroorat nahi. (d) *Retry:* handler fail ho to `max_attempts` (default 3) tak dobara queue mein; uske baad `failed`. Abhi retry bina intezar ke hota hai; backoff Day 16 mein. (e) *Demo handler:* jab tak asli agents nahi, worker ek simulated run karta hai jis ka result saaf "demo" likha hota hai; asli agents is handler ki jagah lenge. Limit: ek task ka handler lease (60s) se lamba bina `checkpoint()` ke nahi chalna chahiye, warna doosra worker usay utha lega.
10. **LLM gateway ki tafseel (Day 8).** Code `app/llm/`. (a) Har LLM call `LLMGateway.complete(request, task_id=...)` se guzarti hai; agent kabhi provider ko seedha nahi bulata. (b) *Provider* ek chhota interface hai: `fake` (default: koi network/paisa nahi, deterministic, tests aur development ke liye), `gemini`, `anthropic` (REST, `httpx`; API key header mein, URL mein nahi). Naya provider = ek chhoti class. (c) *Retry:* sirf waqti errors (429, 5xx, timeout, connection) par, exponential backoff + jitter, provider ka `Retry-After` maana jata hai (cap 30s); 401/403/400 par foran ruk jata hai. (d) *Budget:* har call se pehle `spent >= tasks.budget_usd` ho to `BudgetExceeded` aur provider ko call hi nahi jati; task `failed` hota hai. Parallel steps mein ek-do in-flight calls budget se thora upar ja sakti hain (check call se pehle hota hai). (e) *Cost log:* har kamyab call `llm_usage` mein (tokens, model, cost, latency). Cost Decimal mein, 6 decimals par **upar** round, taake chhoti call kabhi 0 na dikhe. (f) *Prices code mein nahi:* `AIW_LLM_PRICES` se. Asli model ki price na ho to worker shuru hi nahi hota, warna budget guard chupke se bekaar ho jata. (g) Thinking models ke "thoughts" tokens output ki tarah ginte jate hain. (h) *Worker heartbeat:* ab runner background thread se lease barhata hai, is liye lambi LLM call ke dauran doosra worker task nahi utha leta (Day 7 ki "checkpoint zaroori" wali limit khatam). (i) Usage record na ho sake (DB masla) to jawab zaya nahi hota; error poori tafseel ke saath log hota hai.
11. **Manager aur plan (Day 9).** Code `app/manager/`. (a) Plan JSON: `goal`, `deliverable`, `success_criteria` (1-5), `steps` (1-8; har step `id`, `agent`, `instruction`, `depends_on`, `expected_output`). (b) Plannable agents sirf research, data_analyst, content, seo, developer. QA aur Manager plan ke steps nahi: QA har result par khud chalega. (c) *Model suggest karta hai, code faisla karta hai:* validation code mein (max 8 steps, ids, agents, self/duplicate/missing dependency, cycle via Kahn). Ghalat plan par ghaltiyan model ko wapas bhej kar max 2 repair rounds; phir bhi ghalat ho to task `failed` safe message ke saath (andruni tafseel user ko nahi). Model ka `source` ignore. (d) *fake provider par offline keyword rules:* koi LLM call ya cost nahi, UI mein "Offline rules" likha aata hai; asli provider par `llm:<model>`. (e) *Save:* ek transaction mein fenced `tasks.plan` update, purane steps delete, naye insert (`clock_timestamp()` se order mehfooz), `plan_created` event; retry par duplicates nahi. (f) Agents abhi nahi, is liye steps `pending` rehte hain aur task imandar demo result ke saath complete hota hai; UI task khatam hone par pending ko "Not run" dikhata hai. (g) `execution_levels()` independent steps ko groups mein deta hai (Day 10 mein parallel). (h) Deferred: clarification sawal (`waiting_input`) aur plan approval. Limit: offline rules sirf keywords dekhte hain, is liye plan mota-moti hota hai; behtar plan ke liye asli provider chahiye.
12. **Graph executor (Day 10).** Code `app/graph/`. (a) *LangGraph ka faisla:* LangGraph is environment mein install nahi ho saka, is liye bina test ke us ka code nahi likha; chhota dependency-free executor banaya (asal threads par test hua). `StepRunner` aur `StepSink` interfaces ke peechay asli agents aur baad mein LangGraph wrapper (checkpointing ke liye) lag sakta hai. Decision 3 (LangGraph) ka maqsad abhi poora nahi hua: durable checkpoint/resume Day 16 mein dekha jayega. (b) *Scheduling:* ready step (saari dependencies complete) foran shuru, `max_parallel` (default 3) tak; kisi slow unrelated step ka intezar nahi. (c) *Shared state:* `SharedState` lock ke andar; har step sirf apni key mein likhta hai; step ko sirf apni dependencies ke outputs milte hain. (d) *Failure:* step fail to uske dependents `skipped`, baqi branches chalti hain; koi step fail ho to task `failed` (step retry Day 16). Andruni exception user ko nahi dikhti ("The step failed."). (e) *Fencing:* har step write `attempts` aur task status (`planning`/`running`) se fenced, aur status guarded (`pending -> running -> completed/failed`, `pending -> skipped`), tabdeeli + event ek transaction mein. (f) *Cancel:* write refuse ya lease loss par executor ruk jata hai; chalta hua thread kill nahi hota, is liye asli agents ko khud cancel check karna hoga. (g) Abhi runner simulated hai, is liye UI "Simulated" dikhata hai, "Done" nahi.
13. **Research agent aur search (Day 11).** Code `app/agents/`, `app/search/`. (a) *Search provider:* `fake` (offline) aur `tavily` (free tier hai, API simple, page ka text bhi deta hai). `SearchProvider` interface hai, naya provider ek chhoti class hai. (b) *Hamara server kisi search result ke URL par request nahi bhejta:* page ka text provider ke server par nikalta hai. Warna ek prompt-injected page ya result hamare server ko internal addresses (cloud metadata, localhost) par request bhejne par laga sakta hai (SSRF). Direct fetcher tabhi banega jab DNS pinning ke saath asli network par test ho sakay. (c) *Web text untrusted data:* `<source id=..>` tags ke andar, andar ke `<source` tags neutralise, system prompt mein hidayat par amal na karne ka hukm. (d) *Model likhta hai, code check karta hai:* har finding ka kam az kam ek maujood source lazmi; anjaan source ids hata diye jate hain; bina source wali finding gir jati hai; sizes capped; ek repair round. (e) *Imandari:* `fake` LLM ya `fake` search par output `simulated: true`, UI "Simulated" aur "Sample data only" banner dikhata hai. (f) *Errors:* user ko sirf fixed jumle (key ya provider ka body kabhi nahi); budget/credentials/transient LLM errors step failure banti hain. (g) *Router:* `AgentRouter` agent ke naam se runner chunta hai; jo agent nahi bana wo simulated. Runner task-wise banta hai taake agent ko apna task id (usage ke liye) mile. (h) Limits: ek hi search round, search credits budget mein nahi, usage abhi per-task (per-step nahi).
14. **Writer, QA aur revision loop (Day 12).** Code `app/agents/writer.py`, `qa.py`. (a) *Faisla code ka, model sirf score deta hai:* pass = koi major issue nahi AUR score >= 70; code ke apne checks (chhota draft, placeholder, anjaan/missing citation) hamesha chalte hain, is liye "model ne pass kaha" jhoothi citation wale draft ko pass nahi kar sakta. Model ka review parha na jaye to code ke checks par faisla aur saaf note. (b) *Loop step ke andar:* "sirf kharab step dobara" apne aap ho jata hai; max 2 revisions, yani zyada se zyada 3 drafts + 3 reviews (6 model calls), is liye kharcha bounded hai. Limit ke baad draft `needs_review` ke saath wapas, task fail nahi hota, magar result message mein saaf likha hota hai. (c) *Citations:* anjaan `[S#]` final text se hat jate hain; "Sources" list code banata hai (sirf cite kiye hue), model nahi. (d) *Source ids:* kayi research steps ke ids ek space mein remap hote hain (URL se de-duplicate), warna dono ka `S1` takrata. (e) *Persistence:* har review `qa_reviews` mein usi transaction mein jati hai jis mein step complete hota hai; ghalat row (`qa_rows.py`) chhor di jati hai taake CHECK constraint step ko na toray. (f) *Simulated propagation:* upstream research sample ho to draft bhi `simulated`, chahe likhne wala model asli ho. (g) *Abhi sirf content agent ka QA:* baqi agents ke saath unka QA aayega. (h) Limits: QA web par facts dobara check nahi karta; AI review ke tokens task budget mein ginte hain; cost per-task.
15. **Live updates: SSE, window ke saath, truth fetch se (Day 13).** Code `app/streaming/`. (a) *Stream sirf "kuch badla" batati hai*: status/steps badlein to frontend normal `GET /tasks/{id}` karta hai, apni copy fragments se nahi banata, is liye missed ya duplicate message state kharab nahi kar sakta. (b) *At-least-once + overlap window*: do parallel steps alag connections se events likhte hain aur id commit se pehle milti hai, to id 11 id 12 ke baad visible ho sakti hai; sirf `id > last` use hamesha ke liye kho deta. Isliye pichhle 10 second bhi dobara padhe jate hain aur `sent` set / client id se duplicate hatte hain. Nayi rows pehle (`ORDER BY (id > :after) DESC, id`) taake 200+ events ka burst unhein dabaye nahi. Asal Postgres par is race ka saboot hai. (c) *fetch, EventSource nahi*: EventSource Authorization header nahi bhej sakta aur token URL mein logs mein leak hota. (d) *Resource hadd*: ek user ki 5 streams, har ek 5 minute, 15s keep-alive, DB connection har poll ke baad pool ko wapas (route `db.close()` karta hai), `Lease` idempotent release (generator ka `finally` aur response background task dono). (e) *Fallback*: 6 lagatar nakami ya purana browser to 3 second polling, aur badge hamesha sach batata hai (Live / Reconnecting / Updating every few seconds). (f) *Limits*: har khuli stream har second DB padhti hai (indexed `events(task_id, id)`); Postgres LISTEN/NOTIFY baad ka option hai; hadd per-process hai; access token stream shuru hote waqt check hota hai (stream 5 minute tak token se zyada jee sakti hai).
16. **Data Analyst: numbers code se, model sirf alfaz (Day 14).** Code `app/data/`, `app/agents/analyst.py`. (a) Sab hisaab Decimal mein; model facts F1..Fn dekhta hai aur har insight ko fact ids cite karni hain, aur sentence ka har number un facts mein hona lazmi hai (chhote integers <=10 chhoot), warna sentence girta hai, ek retry, phir rules writer + note. (b) Model ko raw rows nahi, sirf column names, aggregates aur kam-distinct category values milti hain: ye samjhauta UI mein likha hai. (c) Upload: JSON body, `.csv` only, upload par parse, server ka `{uuid}.csv` naam, atomic attach (ek file ek task). (d) **n8n hataya gaya:** delivery Day 17 mein Python code mein, taake test ho sake aur koi alag service na chalani pare.
17. **SEO: audit code mein, model sirf alfaz (Day 15).** Code `app/seo/audit.py`, `app/agents/seo.py`. (a) Jo cheez naapi ja sakti hai (title/description ki lambai, H1, alt, lang, viewport...) wo rule hai, model ka kaam nahi; score = 100 - 15/error - 7/warning - 2/tip. (b) Model sirf meta title, description, keywords suggest karta hai aur code unhe tab qubool karta hai jab lambai ki hadd mein hon (2 koshish), warna rules ke suggestions aur ek note. (c) Server request mein likha URL kabhi fetch nahi karta (SSRF). Audit ya to request mein paste kiya HTML hota hai ya Writer ka draft; dono na hon to step saaf message ke saath fail.
18. **Developer: code padha jata hai, chalaya nahi (Day 15).** Code `app/agents/developer.py`, `app/devcheck/syntax.py`. (a) Model ka code hamare server par chalana remote code execution hota, is liye sirf parse hota hai (Python `ast`, JSON, HTML/CSS balance, JS `node --check` agar node ho, TypeScript sirf bracket check aur result mein likha hota hai). (b) Path saada relative hona chahiye (<= 4 hisse, `..`, hidden, absolute nahi), <= 6 files, har file <= 40,000 chars. (c) Fail par model ko errors dikha kar ek hi baar theek karwate hain; phir bhi fail to `needs_review` aur file par asli status. "Not checked" kabhi "OK" nahi likhte. (d) `fake` provider par step simulated rehta hai kyunke bina model ke code likhna jhoot hota. (e) Prompt ke fences (`<page>`, `<context>`, ...) ko `_defang` neutral karta hai; Day 15 par pata chala ke ye sirf `<source>` ke liye tha, ab `FENCE_TAGS` sab ke liye.
19. **Resume, plan dobara nahi (Day 16).** Code `app/graph/resume.py`, `resume_store.py`. Har claim par pehle dekha jata hai ke valid saved plan aur matching step rows maujood hain ya nahi. Hain to: complete steps (output ke saath) bache rehte hain, running/failed/skipped steps ek fenced UPDATE se pending hote hain (`attempts` match na kare to kuch nahi badalta), aur executor `done=` se sirf baqi steps chalata hai. Plan kharab ya steps na milen to nayi plan. Faida: crash ya retry par dobara planning ka kharcha aur complete kaam ka zaya hona nahi.
20. **`attempt_base`, fencing token kabhi peeche nahi (Day 16).** `attempts` har claim par badhta hai aur worker ke har update ko fence karta hai. Retry par ise 0 karna purane slow worker ko nayi attempt se takra sakta tha. Is liye migration 0002 ne `attempt_base` joda: koshishein = `attempts - attempt_base`, retry par `attempt_base = attempts`. Retry ek hi atomic UPDATE hai (sirf `failed`, sirf maalik, budget `GREATEST`), is liye do ek saath retry mein ek hi jeetta hai.
21. **Approval teen jagah enforce hoti hai (Day 17).** (a) claim SQL sirf approved rows uthati hai, (b) sender sirf claim ki hui row bhejta hai, (c) database ka CHECK `ck_approvals_delivery_needs_approval`. Code mein ghalti bhi ho jaye to database pending/rejected row ko queue hone nahi deta.
22. **Naamaloom nateeja chhupaya nahi jata (Day 17).** Bhejte waqt worker mar jaye to kisi ko nahi pata mail gayi ya nahi. Row `failed` ho jati hai ("not known whether delivered") aur user `Send again` ka faisla karta hai. Khamoshi se dobara bhejna double mail ban sakta hai.
23. **Webhook URL operator ka config hai, user ka input nahi (Day 17).** User ka diya URL server se call karwana SSRF hai. URL `.env` mein, sirf https (dev mein localhost http), credentials nahi, redirect follow nahi, har request HMAC + timestamp se signed. Email aur webhook dono apne Python code (`smtplib`, `urllib`) mein; n8n use nahi hota.
24. **Report on demand, store kuch nahi (Day 18).** `app/reports/`. Report saved result se click par banti hai: kabhi purani nahi, disk par kuch nahi, koi file path nahi jo attack ho. Ek neutral `ReportDoc` (blocks) se PDF (reportlab) aur Word (python-docx) dono draw hote hain, isliye dono hamesha ek hi baat kehte hain.
25. **Jo dikhaya nahi ja sakta, wo bataya jata hai (Day 18).** PDF mein Arabic/Urdu/Chinese draw nahi hote (shaping nahi). Unhein '?' bana kar report ke aakhir mein note likha jata hai; Word file asal text rakhti hai. Kala dibba chupke se chhaapna jhoot ke barabar hai.
26. **Usage purani rows se, cap database mein (Day 19).** `app/usage/`, `app/memory/`. Usage `llm_usage` se nikalta hai (koi doosra counter nahi jo bigad sake). Memory ki 50 notes ki hadd per-user lock + capped insert se lagti hai, UI par bharosa nahi. Memory abhi agents ko nahi di gayi, aur page yahi likhta hai.
27. **Templates sirf frontend mein (Day 19).** Server call nahi, is liye fail nahi hote; sirf form bharte hain, bhejte nahi.
28. **Hifazat darwaze par aur code padh kar (Day 20).** `app/security/`. Pure-ASGI middlewares (RateLimit, BodyLimit, OriginCheck, SecurityHeaders) FastAPI ke baghair test hote hain. Tarteeb bandhi hui hai: CORS rate limit se bahar (429 par bhi CORS headers), SecurityHeaders sab se bahar. Rate limit process ki memory mein hai: saada aur tez, magar sirf ek worker ke liye; kai workers par proxy par bhi limit lagani hogi.
29. **Lock nahi, throttle (Day 20).** Per-email account lock hamlawar ko asli user bahar karne deta, is liye nahi; Argon2 ki lagat aur per-IP hadein kaafi hain. Static tests (`test_security_static.py`) har commit par eval, shell=True, f-string SQL, be-auth route aur secrets pakadte hain.
30. **Release (Day 21).** Do image (backend, frontend+nginx), ek compose file. nginx hi bahar ka akela darwaza hai: wo site serve karta hai aur `/api` aage bhejta hai, is liye browser ek hi origin se baat karta hai. API aur worker ek hi image hain (command alag), migrations ek alag one-shot service mein. Secrets sirf `.env` mein. Docker ke baghair bhi files ki ghaltiyan pakadne ke liye static tests hain; asli build CI mein hota hai.

## 4. LLM provider recommendation

| Use | Recommended | Paid price per 1M tokens (input / output) |
|---|---|---|
| Development | Gemini Flash-Lite free tier (`gemini-3.1-flash-lite`) | Free tier; paid $0.25 / $1.50 |
| Demo workers | Claude Haiku 5.5 (`claude-haiku-5-5`) | $0.10 / $0.50 (prompt 100K tak) |
| Demo Manager aur QA | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | $2 / $10 |

- Model names `.env` mein honge, code mein hard-code nahi. Models jaldi badalte hain; setup ke din official page se confirm karein.
- Gemini free tier ka data Google apne products behtar karne ke liye use kar sakta hai. **Client ka private data us par mat bhejein.**
- Gemini pricing: https://ai.google.dev/gemini-api/docs/pricing
- Claude pricing: https://docs.claude.com (rates third-party pricing guides se liye gaye, official page par confirm karein)

## 5. Standout features (interview ke liye)

1. Live workflow graph: har agent ka status aur dependency.
2. Plan preview: user run se pehle plan aur andaza cost dekhe.
3. Per-task budget limit: had cross ho to run ruk jaye.
4. Human approval inbox.
5. Run timeline: har LLM/tool call, time, tokens, cost.
6. QA scorecard aur revision history.
7. Sources panel: research ke har claim ka link.
8. Failed step se retry, poora task dobara nahi.
9. Task templates (SEO audit, market research, data report).
10. Demo mode: fake LLM se bina API key ke dashboard chale.

## 6. Security aur authentication

- Password: Argon2 hash. Access token: JWT (15 min). Refresh token: httpOnly cookie, rotate aur revoke.
- Har query `user_id` se filter hogi; ek user dusre ka task na dekh sake.
- Roles: `user`, `admin`.
- Secrets sirf `.env` mein; `.env` Git mein kabhi nahi.
- Web content **untrusted data** hai. Us ke andar likhi instructions follow nahi hongi (prompt injection se bachao).
- Web fetch tool private/internal IP block karega (SSRF).
- Upload: type aur size limit, random filename.
- Developer Agent pehle version mein code **likhta** hai, server par **chalata nahi**. Execution baad mein sirf isolated sandbox mein.
- Sensitive actions (email bhejna, publish karna, webhook call) approval ke baghair nahi chalenge.
- Rate limiting login aur task submit par. CORS sirf apna frontend.

## 7. Error handling aur retries

| Error | Action |
|---|---|
| Timeout, 429, 5xx | Exponential backoff, max 3 tries |
| Ghalat JSON/schema | Error ke saath 1 repair attempt |
| Tool fail | Agent ko error milta hai; step `failed` agar zaroori tool ho |
| QA fail | Feedback ke saath max 2 revisions |
| Revisions khatam | Status `needs_review`, insaan faisla kare |
| Budget ya step limit | Run rok do, partial result save |
| Worker crash | Lease expire hone par job dobara, checkpoint se resume |

Side effect wale actions par idempotency key, taake retry se email do baar na jaye.

## 8. Costs aur infrastructure (andaza)

Assumption: ek medium task = 60,000 input aur 12,000 output tokens. Asal usage test ke baad update hogi.

| Setup | Per task | 100 tasks |
|---|---|---|
| Sab Haiku 5.5 | ~$0.012 | ~$1.20 |
| Sab Gemini 3.1 Flash-Lite (paid) | ~$0.033 | ~$3.30 |
| Haiku workers + Sonnet 5.5 Manager/QA (45k/8k + 15k/4k) | ~$0.079 | ~$7.90 |
| Sab Sonnet 5.5 | ~$0.24 | ~$24 |

- Search: Tavily free plan 1,000 credits/month (https://docs.tavily.com/documentation/api-credits). Basic search 1 credit. 5 searches per research task = takreeban 200 tasks.
- Development: apna PC, Python 3.11+, Node 20+, Docker (Postgres), 8 GB RAM recommended. Hosting cost $0.
- Deployment: ek chota VPS (2 vCPU, 4 GB) andazan $5–25/month, ya free tiers limits ke saath. Hosting rates deploy ke waqt check honge.
