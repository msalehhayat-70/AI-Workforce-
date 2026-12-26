"""Memory ke usool (DB ke baghair). User apne notes khud likhta aur mitata hai; agents abhi unhein parhte nahi (Day 19 ka faisla)."""
from __future__ import annotations

import re

KINDS = ("preference", "note")
MAX_PER_USER = 50
MAX_CONTENT = 500
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069]")


class MemoryRuleError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def clean_content(raw: object) -> str:
    if not isinstance(raw, str):
        raise MemoryRuleError("MEMORY_INVALID", "Write the note as text.")
    text = _CTRL.sub("", raw.replace("\r\n", "\n").replace("\r", "\n"))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise MemoryRuleError("MEMORY_INVALID", "A note cannot be empty.")
    if len(text) > MAX_CONTENT:
        raise MemoryRuleError("MEMORY_TOO_LONG", f"Keep a note under {MAX_CONTENT} characters.")
    return text


def check_kind(kind: object) -> str:
    if kind not in KINDS:
        raise MemoryRuleError("MEMORY_INVALID", "Kind must be 'preference' or 'note'.")
    return str(kind)
