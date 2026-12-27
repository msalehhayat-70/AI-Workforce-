# Agent Workflows

## 1. Task se final output tak

```mermaid
flowchart TD
    A[Task submit] --> B[Manager: samajhna]
    B --> C{Maloomat poori?}
    C -->|Nahi| C1[User se sawal] --> B
    C -->|Haan| D[Plan: steps + dependencies]
    D --> E{Plan valid aur budget ke andar?}
    E -->|Nahi| D
    E -->|Haan| F[Ready steps parallel chalao]
    F --> G[Outputs shared state mein save]
    G --> H{Aur steps baqi?}
    H -->|Haan| F
    H -->|Nahi| I[QA check]
    I -->|Fail, revision baqi| J[Sirf kharab step dobara] --> I
    I -->|Fail, limit khatam| K[needs_review]
    I -->|Pass| L[Manager: final result]
    L --> M[PDF/DOCX report]
    M --> N{Bahar bhejna hai?}
    N -->|Haan| O[Human approval] --> P[Delivery: email / signed webhook]
    N -->|Nahi| Q[Completed]
    P --> Q
```

Task statuses: `queued`, `planning`, `waiting_input`, `running`, `waiting_approval`, `needs_review`, `completed`, `failed`, `cancelled`.

## 2. Agents

| Agent | Responsibility | Input | Output | Tools |
|---|---|---|---|---|
| Manager | Samajhna, plan, delegate, jama karna | Task, files, history | `Plan`, final summary | Agent catalogue |
| Research | Web research | Sawalat, scope | Findings + sources + confidence | web_search, web_fetch |
| Data Analyst | Data saaf karna, analysis | CSV/XLSX, goal | Stats, insights, charts | file_reader, pandas operations, chart_maker |
| Content Writer | Professional writing | Brief, upstream findings | Markdown draft | document formatter |
| SEO | Keywords, on-page audit | URL ya draft, market | Keywords, issues, fixes | web_search, page_audit |
| Developer | Code aur debugging | Requirements, errors | Files, explanation, test notes | syntax_check, file_writer |
| QA | Verify aur feedback | Task, criteria, outputs | pass/fail, score, issues | source_check, schema_check |

Notes:
- Keyword search volume ke liye paid SEO API chahiye hoti hai. Us ke baghair SEO Agent volume ke numbers **nahi banayega**.
- Data Analyst calculations code se hongi (fixed pandas operations), LLM andaze se nahi.

## 3. Manager decision logic

1. Goal, deliverable aur success criteria nikalo.
2. Zaroori maloomat missing ho to sawal karo.
3. Har deliverable ke liye agent catalogue se **kam se kam** zaroori agents chuno.
4. Dependencies set karo. Jin steps ki dependency nahi, woh parallel.
5. Har step ke liye instruction, acceptance criteria aur token budget do.
6. Code se plan validate karo: agent maujood ho, cycle na ho, max 8 steps.
7. Output QA tak bhejo; fail ho to sirf mutaliqa step revise karo.

LLM plan **suggest** karta hai, limits **code** enforce karta hai.

### Plan schema (example)

```json
{
  "goal": "Competitor report for a shoe store",
  "steps": [
    {"id": "s1", "agent": "research", "depends_on": [], "instruction": "Find 5 competitors"},
    {"id": "s2", "agent": "seo", "depends_on": [], "instruction": "Find keyword themes"},
    {"id": "s3", "agent": "content", "depends_on": ["s1", "s2"], "instruction": "Write report"}
  ]
}
```

QA har run mein lazmi hai, is liye plan mein alag se likhne ki zaroorat nahi.

**Day 9 mein jo bana (asal schema):** `goal` (3+ chars), `deliverable`, `success_criteria` (1-5), `steps` (1-8). Har step: `id` (`^[a-z][a-z0-9_]{0,19}$`, jaise `s1`), `agent` (sirf research, data_analyst, content, seo, developer), `instruction` (10-1000 chars), `depends_on` (step ids), `expected_output`. Code reject karta hai: 8 se zyada steps, duplicate id, unknown agent, self-dependency, duplicate ya missing dependency, cycle. Ghalat LLM plan par ghaltiyan wapas bhej kar max 2 repair rounds. Sawal poochna (`waiting_input`) aur plan approval abhi deferred hain.

## 4. Shared state aur communication

Agents aapas mein seedhi chat nahi karte. Sab **shared state** se hota hai.

| Field | Matlab |
|---|---|
| task_id, user_id | Pehchan |
| request, success_criteria | User ka kaam |
| plan | Steps aur dependencies |
| outputs[step_id] | Har step ka structured result |
| artifacts | Files ke references |
| qa_feedback, revision_count | Quality loop |
| budget_used, budget_limit | Cost control |
| errors, approvals | Masail aur ijazat |

- Agent ko sirf apni instruction aur dependency wale outputs milte hain (kam tokens, kam confusion). **Day 13 mein bana (Live view):** worker apne events (`step_started`, `step_completed`, `step_failed`, `step_skipped`) `step_id` ke saath likhta hai; `/stream` unhein browser tak pohunchati hai; agent graph plan ke `depends_on` se banta hai (column = sab se lambe raaste ki gehrai, isliye ek column ke steps parallel chal sakte hain) aur timeline step events ke waqt se. Koi nayi agent logic nahi, sirf dekhne ka tareeqa.

**Day 12 mein bana (Content writer + QA):** dependency outputs (research) -> draft (Markdown, `[S1]` citations) -> QA (code checks + AI review, faisla code ka) -> fail par QA ke notes ke saath dobara likhna (max 2) -> limit ke baad `needs_review`. QA plan ka step nahi, content step ke andar chalta hai. `qa_reviews` table mein history, `revision_count` output ke `revisions` mein.

**Day 11 mein bana (Research agent):** instruction -> 1-3 queries -> search -> S1..Sn sources -> JSON summary (summary, findings[claim, sources], gaps) -> code check (har finding ka maujood source lazmi). Output `task_steps.output` mein; downstream steps (Writer) ko `inputs["s1"]` mein milta hai. Fake providers par `simulated: true`.

**Day 10 mein bana:** `SharedState` (lock ke andar, `outputs[step_id]`), `inputs_for(step)` sirf dependencies deta hai, aur executor ready steps ko parallel chalata hai. `qa_feedback`, `revision_count`, `artifacts`, `approvals` abhi nahi bane (Day 12, 17).
- Parallel steps apne `step_id` ki key mein likhte hain, is liye ek dusre ko overwrite nahi karte.
- **Short-term memory:** LangGraph checkpoint. **Long-term memory:** `memories` table (user preferences, pichle task ka summary). User isay dekh aur delete kar sakega.

**Data Analyst (Day 14):** user ki CSV profile hoti hai (code mein, Decimal), facts F1..Fn aur charts banti hain; model sirf sentences likhta hai aur har number cited fact mein hona lazmi hai, warna sentence girta hai. Model ko raw rows kabhi nahi milti. File na ho to step simulated rehta hai.

**SEO (Day 15):** request mein paste kiya HTML ya Writer ka draft audit hota hai (rules, code mein): issues, severity, fix, score. Model (agar asli ho) sirf title, description, keywords suggest karta hai; lambai ki hadd se bahar ho to rules ke suggestions. Input na ho to step fail. Audit ka `simulated` flag draft se aata hai.

**Developer (Day 15):** asli model ke baghair simulated. Model JSON mein <= 6 files deta hai; code path/size/extension check karta hai, har file ka syntax check (kabhi execute nahi), ek repair round, phir `needs_review` agar kuch fail ho ya file drop hui ho.

**Resume aur retry (Day 16):** koi bhi claim pehle saved plan dekhta hai. Valid ho to complete steps ke outputs executor ko `done=` mein milte hain (dependents un se wahi input lete hain jo normal run mein lete), baqi steps chalte hain. Retry (`POST /tasks/{id}/retry`) failed task ko queue mein wapas daalta hai aur baqi kaam yehi raasta karta hai. Adhoora step shuru se dobara chalta hai (uske model calls dobara bill hote hain).

**Approval aur delivery (Day 17):** task ka aakhri natija (`deliverable`: aakhri content draft, warna analyst summary + key numbers, warna research summary) handler `result` mein rakhta hai. Agar user ne delivery chuni thi to `DbQueue.complete` task ko `waiting_approval` mein rok deti hai aur pending approval banati hai. User Approvals page par bilkul wahi message parhta hai jo jayega. Approve par delivery thread (worker ke andar) SMTP ya signed webhook se bhejta hai; reject par kuch nahi. Sample (simulated) natija `[Sample]` subject aur banner ke saath jata hai.

**Report (Day 18):** task khatam hone par (ya approval ke intezar mein) user PDF ya Word download kar sakta hai. Report plan ke order mein har agent ka kaam dikhati hai: research (findings, sources), content (draft, QA result), analyst (numbers, chart tables), SEO (score, issues), developer (code + warning ke chalaya nahi gaya). Simulated step ko "(Simulated)" likha jata hai aur pehle page par warning aati hai.

**Memory (Day 19):** user ke notes (preference/note) `memories` mein rakhe jate hain aur sirf user ko dikhte hain. **Agents abhi in notes ko parhte nahi.** Agar baad mein Manager ke prompt mein shamil honge to woh untrusted data ke taur par fence honge. Templates sirf New task form bharte hain; kisi agent ko nahi chhoote.

**Hardening (Day 20):** agents ya workflow mein koi tabdeeli nahi. Rate limit sirf API ke darwaze par lagti hai; worker aur agents us se bahar chalte hain.
