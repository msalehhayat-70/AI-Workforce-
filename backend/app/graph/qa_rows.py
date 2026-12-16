"""Step output mein `qa_reviews` ho to unhein `qa_reviews` table ki rows banata hai. Pure Python (database ke baghair test hota hai).
Table ke CHECK constraints (verdict pass/fail, score 0-100, revision >= 0) ki wajah se ek ghalat row poore step ki likhai tod sakti thi:
is liye yahan har row validate hoti hai aur ghalat rows chupke se chhod di jati hain (step ka asal output phir bhi save hota hai)."""
import json
from typing import Any

MAX_REVIEWS = 10


def qa_rows(output: dict[str, Any]) -> list[dict[str, Any]]:
    raw = output.get("qa_reviews")
    rows: list[dict[str, Any]] = []
    for r in raw[:MAX_REVIEWS] if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        score, rev, verdict = r.get("score"), r.get("revision_no"), r.get("verdict")
        if verdict not in ("pass", "fail") or isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
            continue
        if isinstance(rev, bool) or not isinstance(rev, int) or rev < 0:
            continue
        issues = r.get("issues") if isinstance(r.get("issues"), list) else []
        rows.append({"verdict": verdict, "score": score, "revision_no": rev, "issues": json.dumps(issues[:20])})
    return rows
