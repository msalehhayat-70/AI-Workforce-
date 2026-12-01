# AI Virtual Workforce: Architecture

Status: **Proposed (approval pending)**. Abhi koi application code nahi likha gaya.

## 1. System overview

User business task likhta hai. Manager Agent plan banata hai, zaroori agents chunta hai, unka kaam chalata hai, QA se verify karwata hai aur final report deta hai.

| Layer | Technology | Kaam |
|---|---|---|
| Frontend | React, Vite, TypeScript, Tailwind, shadcn/ui, React Flow, TanStack Query | Dashboard aur live workflow |
| API | FastAPI, Pydantic | Auth, tasks, approvals, reports |
| Worker | Python process | Lambe agent runs |
| Orchestration | LangGraph | Plan, delegation, parallel run, pause/resume |
| LLM Gateway | Apni choti Python layer | Provider switch, retry, cost log |
| Database | PostgreSQL | Data, job queue, checkpoints |
| Files | Local disk, baad mein S3-compatible | Uploads aur reports |
| Automation | n8n (optional) | Approved result ko email/Sheets/Slack bhejna |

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
    API -->|approval ke baad| N[n8n webhook]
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
