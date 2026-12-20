"""Bhejne wali cheez (pure functions, koi I/O nahi): deliverable chunna, payload banana, email/subject validate karna.
Yahan ke checks ka maqsad: header injection (newline), lamba subject, aur ghalat/ajeeb recipient rokna."""
import re
from typing import Any

BODY_MAX = 20_000
SUBJECT_MAX = 150
EMAIL_MAX = 254
# Saada, ihtiyati regex: ek '@', local part mein sirf aam characters, domain mein kam az kam ek dot. Quotes, spaces, newline manzoor nahi.
_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)+$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def validate_email(value: str) -> str:
    v = value.strip() if isinstance(value, str) else ""
    if not v or len(v) > EMAIL_MAX or not _EMAIL.match(v) or ".." in v:
        raise ValueError("Enter a valid email address.")
    return v


def clean_subject(title: str, *, sample: bool) -> str:
    s = " ".join(_CONTROL.sub(" ", title or "").split()) or "Your AI Workforce result"
    prefix = "[Sample] " if sample else ""
    room = SUBJECT_MAX - len(prefix)
    s = s if len(s) <= room else s[: room - 1].rstrip() + "…"
    return prefix + s


def pick_deliverable(step_ids: list[str], outputs: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Plan ke order mein aakhri content step, warna analyst summary, warna research summary. Kuch na ho to None (bhejne ko kuch nahi)."""
    ordered = [outputs[i] for i in step_ids if isinstance(outputs.get(i), dict)]
    for out in reversed(ordered):
        if isinstance(out.get("body"), str) and out["body"].strip():
            title = out.get("title") if isinstance(out.get("title"), str) else ""
            return {"title": title, "body": out["body"], "sample": out.get("simulated") is True}
    for out in reversed(ordered):
        if isinstance(out.get("dataset"), dict) and isinstance(out.get("summary"), str) and out["summary"].strip():
            facts = [f["text"] for f in out.get("facts", []) if isinstance(f, dict) and isinstance(f.get("text"), str)][:10]
            body = out["summary"].strip() + ("\n\nKey numbers:\n" + "\n".join(f"- {t}" for t in facts) if facts else "")
            name = out["dataset"].get("filename") if isinstance(out["dataset"].get("filename"), str) else "your data"
            return {"title": f"Analysis of {name}", "body": body, "sample": out.get("simulated") is True}
    for out in reversed(ordered):
        if isinstance(out.get("summary"), str) and out["summary"].strip() and isinstance(out.get("findings"), list):
            return {"title": "Research summary", "body": out["summary"].strip(), "sample": out.get("simulated") is True}
    return None


def build_payload(deliverable: dict[str, Any] | None) -> dict[str, Any] | None:
    if deliverable is None:
        return None
    sample = bool(deliverable.get("sample"))
    body = _CONTROL_KEEP_NL.sub("", str(deliverable["body"]))[:BODY_MAX].strip()
    if not body:
        return None
    return {"subject": clean_subject(str(deliverable.get("title", "")), sample=sample), "body": body, "sample": sample}


_CONTROL_KEEP_NL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

SAMPLE_BANNER = "SAMPLE: this result was produced with simulated data and is not a real analysis.\n\n"
FOOTER = "\n\n--\nSent by AI Workforce after you approved it."


def email_text(payload: dict[str, Any]) -> tuple[str, str]:
    """(subject, plain-text body) jo asal mein bheji jati hai; approval screen par bilkul yehi dikhaya jata hai."""
    body = payload.get("body", "")
    if payload.get("sample"):
        body = SAMPLE_BANNER + body
    return payload.get("subject", ""), body + FOOTER
