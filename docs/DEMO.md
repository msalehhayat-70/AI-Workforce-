# Demo script

Portfolio ya interview mein dikhane ke liye 6-7 minute ka safar. Pehle `docker compose --profile app up -d --build`
(DEPLOYMENT.md) aur `python scripts/demo.py` chala kar dekh lein ke sab OK hai. Default provider `fake` hai: koi paisa ya
network nahi lagta, to demo kabhi "AI down" nahi hota. Asli AI dikhana ho to pehle `.env` mein key daalein aur budget chhota rakhein.

**Sach pehle bata dein.** Fake provider ke saath agents ke jawab nakli (deterministic) hote hain. Poora pipeline asli hai:
queue, plan, parallel graph, resume, approvals, reports, limits. Sirf "AI ka text" asli nahi hota.

## Mahaul

- Browser http://localhost:8080 (dark ya light, dono theek).
- Ek second tab mein terminal: `docker compose --profile app logs -f worker`.

## Kahani (kya kehna aur kya dikhana)

1. **Masla (20 sec).** "Ek chhota business roz research, report aur SEO ka kaam haath se karta hai. Ye system ek Manager aur 6 agents se wo kaam karwata hai."
2. **Register aur login (30 sec).** Naya account. Dikhayein: account banne ka animation, phir sign-in page par email pehle se bhara hua.
3. **New task (60 sec).** "Task templates" mein se "Market research" chunein, phir **Create**. Bataein: *budget* (default $0.50) har task par hard limit hai.
4. **Live page (90 sec).** Task page kholein. Status Queued -> Planning -> Running khud badalta hai. Dikhayein:
   - **Plan panel:** Manager ne steps banaye (research, writer, QA...). "Ye plan JSON hai jise code validate karta hai, model par bharosa nahi."
   - **Agent graph:** jo steps ek doosre par nirbhar nahi, wo saath chalte hain.
   - **Activity:** har event live aata hai (server-sent events), refresh ki zaroorat nahi.
5. **Crash se bachna (60 sec, mazedaar).** Task chalte hue terminal mein `docker compose --profile app restart worker`.
   Activity mein "Resuming" aata hai; jo steps ho chuke the dobara nahi chalte. "Isi liye paisa dobara kharch nahi hota."
6. **Approvals (60 sec).** Naya task banate waqt "Email it to me" chunein (SMTP set ho) ya webhook. Natija **Approvals** page par rukta hai.
   "Approval ke baghair kuch bahar nahi jata." Approve karein; delivery ka status dikhayein.
7. **Reports (30 sec).** Task page par **Download PDF** aur **Download Word**. File kholein.
8. **Dashboard (45 sec).** Overview (30 din ka kharcha), Usage (roz ka chart, model ke hisaab se), Memory (note jo aap yaad rakhwate hain).
9. **Hifazat (45 sec).** Login page par ghalat password 12 dafa: 429 ka saaf message aata hai. "Rate limit, size limit, security headers, aur aise tests jo `eval` ya bina-login route par build tod dete hain."

## Sawal jo poochhe ja sakte hain

| Sawal | Sach jawab |
|---|---|
| Kya ye LangGraph hai? | Nahi. LangGraph yahan install nahi ho saka tha, to ek chhota dependency-free executor likha (parallel levels, shared state). Plan ka format aisa hai ke baad mein LangGraph par lagana aasan hai. |
| Kya ye n8n par chalta hai? | Nahi. Email aur webhook Python mein hain (signed, replay-safe). |
| Agents asli AI par chalte hain? | Gemini ya Anthropic provider se, jab key di jaye. Default `fake` hai taake demo aur tests muft aur pakke rahein. |
| Kitne users tak? | Ek process, ek Postgres: chhote team ke liye. Rate limiter process ke andar hai; zyada replicas ke liye proxy par bhi limit chahiye (SECURITY.md). |
| Test kitne hain? | 700 se zyada Python tests, 162 frontend unit tests, 390 se zyada browser checks, aur asli Postgres par SQL checks. Mutation checks se tests ko jaan boojh kar toda gaya aur pakde gaye. |
| Kya audit hua? | Dependency audit CI mein chalta hai; penetration test nahi hua. |
