# Deployment

Do raaste hain: **local Docker** (demo ke liye, 2 minute) aur **production** (https ke saath, apne server par).
Yahan Docker daemon nahi tha, is liye images yahan build nahi hui; `docker compose config`, static tests aur nginx ki CSP ka asli Chromium test chale hain.
Pehli asli build aap ke PC par hogi (neeche "Pehli dafa" dekhein).

## 1. Local: poora stack ek command se

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # output .env mein AIW_JWT_SECRET= ke aage paste karein
docker compose --profile app up -d --build
docker compose --profile app ps          # api "healthy", migrate "exited (0)"
```

Browser mein **http://localhost:8080**. Chhe cheezein chalti hain:

| Service | Kaam |
|---|---|
| `db` | Postgres 16. Port sirf `127.0.0.1:5432` par |
| `migrate` | Ek dafa `alembic upgrade head`, phir khatam. `api` aur `worker` iske baad hi shuru hote hain |
| `api` | FastAPI, ek process (rate limiter process ke andar hai). Host par publish nahi, sirf `web` ko dikhti hai |
| `worker` | `python -m app.worker`: queue se tasks uthata hai |
| `web` | nginx: React site serve karta hai aur `/api/` ko `api` par bhejta hai. Yahi bahar ka akela darwaza hai (port 8080) |

Uploads ek named volume `aiw_uploads` mein hain jo `api` aur `worker` dono ko `/data/uploads` par dikhta hai.
Database `aiw_pgdata` volume mein. `docker compose --profile app down` data rakhta hai; `down -v` sab mita deta hai.

Development ka purana tareeqa wahi hai: `docker compose up -d db` (sirf Postgres, `.env` ki zaroorat nahi).

## 2. Check

```bash
python scripts/demo.py                    # http://localhost:8080 par poora safar: register -> task -> report -> logout
```

Har step OK/FAIL dikhata hai, sab theek ho to exit code 0. Default `AIW_LLM_PROVIDER=fake` hai, to koi key ya paisa nahi lagta.
`curl -i http://localhost:8080/api/v1/health` mein `x-content-type-options` aur `content-security-policy` dikhne chahiye.

## 3. Asli AI, email, search

Chabiyan sirf `.env` mein (Git mein kabhi nahi). Compose `.env` ko seedha `api`, `worker` aur `migrate` mein pahunchata hai, is liye
`backend/.env.example` ki koi bhi `AIW_...` setting yahan bhi kaam karti hai:

```
AIW_LLM_PROVIDER=gemini
AIW_LLM_MODEL=<model name>
AIW_GEMINI_API_KEY=...
AIW_LLM_PRICES={"<model name>": [0.25, 1.5]}
```

Phir `docker compose --profile app up -d` (containers naye env ke saath dobara bante hain).
Client ka private data free-tier provider ko nahi jana chahiye (SECURITY.md).

## 4. Production (apna server)

1. `.env` mein: `AIW_ENVIRONMENT=production`, lamba `AIW_JWT_SECRET`, naya `POSTGRES_PASSWORD`, `AIW_CORS_ORIGINS=["https://aap-ka-domain"]`.
   Production mein ghalat settings par `api` start hi nahi hoti (default secret, `http://` ya `*` origin, rate limit band, insecure webhook).
2. **HTTPS zaroori hai.** Compose khud TLS nahi karta. `web` (port 8080) ke aage ek TLS terminator rakhein (Caddy, ya nginx + certbot, ya cloud load balancer).
   Wo `X-Forwarded-Proto: https` aage bheje. Refresh cookie `Secure` hai, to http par login kaam nahi karega.
3. **Asli client IP.** `web` ka nginx `X-Forwarded-For` ko apne `$remote_addr` se overwrite karta hai. Agar `web` ke aage TLS terminator hai,
   to `$remote_addr` terminator ka IP hoga aur sab users ek saath rate limit ho jayenge (429 baar baar). Hal: `web/nginx.conf` ke `server` block mein
   ye do lines (terminator ka asli address ya range likhein, kabhi `0.0.0.0/0` nahi, warna koi bhi IP jhoota bata sakta hai):
   ```
   set_real_ip_from <terminator ka IP ya range>;
   real_ip_header X-Forwarded-For;
   ```
   Phir `$remote_addr` asli client ka IP ban jata hai, aur API tak wahi pahunchta hai.
4. API ko ek hi process rakhein (image ka default). Kai replicas chalane hon to rate limit proxy par bhi lagayen (SECURITY.md).
5. Backup: `docker compose exec db pg_dump -U aiw aiw > backup.sql`. Volumes ka snapshot bhi lein (`aiw_uploads` mein CSV files hain).
6. Update: naya code kheenchein, `docker compose --profile app up -d --build`. `migrate` khud naye migrations lagata hai.

## 5. CI (GitHub Actions)

`.github/workflows/ci.yml`, har push aur pull request par:

| Job | Kya karta hai |
|---|---|
| `backend` | Postgres 16 service, `alembic upgrade head`, `downgrade base`, phir `upgrade head`; phir `pytest` (queue tests samet) |
| `frontend` | `npm test` aur `npm run build` (type-check samet) |
| `docker` | `docker compose --profile app config` aur `build` (backend aur frontend dono images) |
| `audit` | `pip-audit` aur `npm audit`. `continue-on-error`: naye advisories par bina code badle fail ho sakta hai, is liye merge nahi rokta; natija khud dekhein |

Workflow ke paas sirf `contents: read` hai, koi secret use nahi hota, aur `pull_request_target` nahi hai.

## 6. Pehli dafa (jo yahan nahi hua)

Ye sab aap ke PC par pehli baar chalega; agar kuch toote to error mujhe bhej dein:
`docker compose --profile app build` (dono images), `up`, `scripts/demo.py`, aur GitHub par CI ka pehla run.
Mumkin masle: pip ya npm ke version ka farq, nginx image ka tag, ya Windows par line endings. Har ek ka ilaaj chhota hoga.

## 7. Masle

| Alamat | Wajah aur hal |
|---|---|
| `env file ... .env not found` | `cp .env.example .env` |
| `api` start nahi hota, log mein "kam az kam 32 characters" | `AIW_JWT_SECRET` khaali ya chhota hai |
| `migrate` fail | `docker compose --profile app logs migrate`; aam tor par database abhi tayyar nahi ya password ghalat (`POSTGRES_PASSWORD` badalne ke baad purana volume: `down -v`) |
| Browser: "Cannot reach the server" | `docker compose --profile app ps`: `api` healthy hai? `web` ke logs dekhein |
| Live stream ruk ruk kar aati hai | Aap ke aage wala proxy buffering kar raha hai; `proxy_buffering off` wahan bhi chahiye |
| 429 baar baar | Sab users ek IP lag rahe hain: `X-Forwarded-For` ka intezam (upar, point 3) |
| PDF mein sawal ke nishan | Urdu/Arabic/Chinese PDF mein draw nahi hote; Word report lein |
