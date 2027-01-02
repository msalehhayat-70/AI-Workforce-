# Security

Ye file batati hai ke system kin cheezon se kaise bachta hai, **har control kis cheez se verify hua**, aur kya abhi verify nahi hua. Jo verify nahi hua wo "Not verified" likha hai, chhupaya nahi.

Verification ke tareeqe: **T** = automated test jo yahan chala, **S** = static test (code ko padh kar, har commit par), **M** = mutation check (jaan boojh kar code toda, test ne pakda), **R** = asli Postgres par chala, **N** = abhi chala nahi.

## 1. Controls

| Khatra | Control | Kahan hai | Verified |
|---|---|---|---|
| Password chori / guessing | Argon2id; login par dummy hash (email ka pata nahi chalta); har ghalti ka ek hi jawab | `core/passwords.py`, `auth_service` | T (Day 3), route N |
| Brute force aur flooding | Rate limit per IP: login 10/min aur 60/ghanta, register 5/ghanta, refresh 60/min, task/retry/cancel 20/min, report 20/min, upload 20/min, memory 30/min, approvals 30/min, baaqi sab 600/min. 429 + `Retry-After` | `security/ratelimit.py`, `policy.py`, `middleware.py` | T, M |
| Limit se bachne ki koshish | `/tasks/` aur `/tasks` ek hi rok; X-Forwarded-For par sirf tab bharosa jab `AIW_TRUSTED_PROXY_COUNT` set ho, aur tab bhi right-most (proxy ne lagayi) entry; IPv6 ka poora /64 ek ginta hai; nakli keys se memory nahi bharti (hadd 20,000 keys) | `middleware.client_ip`, `RateLimiter._trim` | T, M |
| Bari body se memory/CPU khana | JSON body ki hadd `AIW_MAX_BODY_BYTES` (1 MB), upload ki apni; Content-Length dekh kar foran, aur chunked body gin kar; jhoota Content-Length bhi nahi chalta | `BodyLimitMiddleware` | T, M |
| Cross-site (CSRF) | Refresh cookie `HttpOnly`, `SameSite=Lax`, `Secure` (production), sirf `/api/v1/auth` par; upar se `refresh` aur `logout` par Origin check (galat ya `null` Origin = 403). Baaqi routes Bearer token se chalte hain, cookie se nahi | `api/auth.py`, `OriginCheckMiddleware` | T, S, M |
| Token chori | Access token sirf memory mein (localStorage nahi), 15 min; refresh rotation + reuse detection; JWT mein algorithm pinned (`alg: none` nahi chalta) | `core/tokens.py`, `auth_service`, frontend `client.ts` | T, S |
| Browser hamle (clickjacking, sniffing) | `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, COOP/CORP, API par `CSP default-src 'none'; frame-ancestors 'none'`, HSTS production mein; app ke apne headers (jaise report ka Cache-Control) nahi badalte | `SecurityHeadersMiddleware` | T, M |
| CORS galat khulna | Sirf `AIW_CORS_ORIGINS`, methods aur headers ki fehrist (`*` nahi); production mein sirf `https://` | `main.py`, `config.py` | S, M (production check: N) |
| Dusre ke data tak pohonchna | Har query `user_id` se bandhi; dusre ka object 404 (403 nahi) | har service/SQL | T, R |
| Be-auth route | Har route par `get_current_user`, siwa 6 public routes ki fehrist ke | `api/*.py` | S, M |
| SQL injection | Har SQL bound parameters se; `text()` ko f-string/`+`/`%` nahi milti (alias ke saath bhi dekha jata hai) | `*/sql.py`, services | S, M, R |
| XSS | React text escape karta hai; `dangerouslySetInnerHTML`, `innerHTML`, `eval`, `document.write` koi nahi; server ka HTML text ki tarah dikhta hai; `target=_blank` par `noopener` | frontend `src/` | S, M, browser checks |
| Kharab code chalna | `eval`, `exec`, `shell=True`, `pickle`, `os.system`, TLS verify band: koi nahi; Developer agent ka code kabhi chalaya nahi jata | `app/` | S, M |
| SSRF | Server user ya search ke diye URL kabhi fetch nahi karta; webhook URL sirf operator ki env se, https, redirect band | `delivery/senders.py`, `search/` | T (Day 17) |
| Prompt injection | Web text aur file ka content fenced data hai; tags neutral kiye jate hain; model ko raw CSV rows nahi milti | agents | T (Day 9 se 15) |
| Bina ijazat bhejna | Email/webhook sirf approved row par; 3 jagah enforce (claim SQL, sender, DB CHECK) | `delivery/` | T, R (Day 17) |
| Secrets ka leak | API keys `SecretStr`; `jwt_secret`, `database_url`, webhook URL repr/log mein `***`; logging mein password/token format nahi hote; repo mein `.env` ya key jaisi cheez nahi | `config.py`, `.env.example` | S, M |
| Production mein kamzor config | Default JWT secret, `*` ya `http://` CORS, insecure localhost webhook, rate limit band: sab par app start hi nahi hoti | `config.py` | S (string maujood), instantiate: N |
| API ka naqsha | `/docs`, `/redoc`, `/openapi.json` production mein band | `main.py` | S, M |
| Report/file se hamla | Report ka text saaf kiya aur capped; file ka naam slug; upload sirf CSV, hadd ke saath | `reports/`, `data/` | T (Day 14, 18) |

## 2. Middleware ki tarteeb

Bahar se andar: `SecurityHeaders` -> `RequestID` -> `CORS` -> `OriginCheck` -> `BodyLimit` -> `RateLimit` -> app. CORS rate limit se **bahar** hai taake 429 aur 413 par bhi CORS headers hon (warna browser sirf "network error" dikhata aur user ko wajah na milti). `SecurityHeaders` sab se bahar hai taake rok lagne wale jawab par bhi headers hon. Ye tarteeb ek static test mein bandhi hai.

## 3. Jo abhi mehfooz NAHI hai (sach)

1. **Rate limiter ek process ke andar hai.** Kai API workers ya replicas chalayen to har ek apni ginti rakhta hai (hadd multiply ho jati hai), aur restart par ginti saaf. Docker image mein `uvicorn` ek hi process chalata hai (default, `--workers` nahi), to compose mein ye theek hai. Kai replicas chalayen to reverse proxy (nginx `limit_req`) par bhi wahi hadein lagayen. Is ka test yahan nahi ho sakta.
2. **Hadein IP par hain.** Ek office/NAT ke peeche kai user ek IP share karte hain; hadein kushada rakhi hain, magar band nahi. Per-user hadd nahi lagi.
3. **Per-email login throttle ya account lock nahi.** Ek account par kai IPs se hamla sirf Argon2 ki lagat se dheema hota hai. Lock lagana hamlawar ko asli user ko bahar karne ka tareeqa de deta hai, is liye jaan boojh kar nahi lagaya.
4. **Email verification, password reset aur MFA nahi hain.** Koi bhi email se register kar sakta hai (rate limit ke andar).
5. **`jwt_secret` aur `database_url` `SecretStr` nahi, redacted `str` hain** (purane callers seedha `str` maangte hain). Repr/log mein nahi dikhte, magar code mein khulay `str` hain. Static test sirf itna dekhta hai ke wo redact fehrist mein hon.
6. **Frontend CSP ab hai (Day 21, `frontend/nginx.conf`), magar sirf wahan jahan ye nginx lagta hai.** Policy: `script-src 'self'` (inline script nahi; theme wali script isi liye alag file `theme-init.js` mein gayi), `frame-ancestors 'none'`. `style-src` mein `'unsafe-inline'` hai kyunke React inline styles use karta hai. Wo kisi aur server par serve ho to wahan bhi yahi headers lagane honge. CSP asli Chromium mein test hui: nginx.conf ki headers ek chhote server se laga kar app chalayi (6 checks: theme file chali, login, `/api` proxy, report download, koi CSP violation nahi); purani inline script par wahi check fail hota hai. Asli nginx nahi chala, is liye pehli dafa browser console mein CSP errors zaroor dekhein.
7. **SSE stream connections:** per-user cap hai (`AIW_MAX_STREAMS_PER_USER`, default 5, process ke andar) aur 60 naye connections/min per IP. Kai replicas par cap per-process rahega.
8. **Dependency audit nahi hua** (`pip-audit`, `npm audit`): network nahi tha. Apne PC par chalayen.
9. **Penetration test nahi hua.** Sab kuch automated tests aur code padhne par mabni hai.
10. **FastAPI ke raste ki wiring** (`main.py` mein middleware lagana, `conftest.py`) yahan chali nahi (FastAPI install nahi tha). Middleware ka asli logic ASGI harness se test hua, aur lagne ki tarteeb static test se. Aap ke PC par `pytest` se pehli dafa poora chalega.
11. **Uvicorn `Server:` header** bhejta hai. Production mein `--no-server-header` se chalayen.

## 4. Apne PC par chalane ke liye

```bash
cd backend
pytest tests/test_ratelimit.py tests/test_security_middleware.py tests/test_security_static.py   # security tests
pip install pip-audit && pip-audit -r requirements.txt                                            # dependencies
cd ../frontend && npm test && npm audit                                                           # frontend
```

Asli check (backend chalta ho): `curl -i http://localhost:8000/api/v1/health` mein security headers dekhen; login ko 12 dafa galat password se bulayen, 11wi par `429` aur `Retry-After` aana chahiye.

## 5. Production se pehle ki fehrist

- [ ] `AIW_ENVIRONMENT=production`, naya lamba `AIW_JWT_SECRET`, strong database password
- [ ] `AIW_CORS_ORIGINS` sirf apna `https://` frontend
- [ ] Reverse proxy ke peeche ho to `AIW_TRUSTED_PROXY_COUNT` barabar proxies ki tadad (warna sab ek hi IP ginte jayenge)
- [ ] Ek hi API worker, ya proxy par bhi rate limit
- [x] Frontend par CSP aur nginx `client_max_body_size 4m`: `frontend/nginx.conf` mein hain (Day 21)
- [ ] HTTPS har jagah (compose TLS nahi karta; docs/DEPLOYMENT.md point 2 aur 3)
- [x] `uvicorn --no-server-header`: backend `Dockerfile` ke CMD mein hai (Day 21)
- [ ] `pip-audit` aur `npm audit` saaf (CI ka `audit` job chalata hai, merge nahi rokta; natija khud dekhein)
- [ ] `.env` Git mein nahi; API keys sirf server ke environment mein
