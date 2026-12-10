"""Nakli provider: development aur tests ke liye. Koi network ya paisa nahi. Deterministic.

`script` se har call ke liye jawab ya error pehle se tay kiya ja sakta hai (failure injection)."""
import math
from collections.abc import Sequence

from app.llm.models import LLMRequest, ProviderReply


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


class FakeProvider:
    name = "fake"

    def __init__(self, script: Sequence[str | ProviderReply | Exception] | None = None) -> None:
        self._script = list(script) if script is not None else None
        self.calls: list[tuple[LLMRequest, str]] = []

    def complete(self, request: LLMRequest, model: str) -> ProviderReply:
        self.calls.append((request, model))
        prompt = "\n".join(m.content for m in request.messages) + (request.system or "")
        if self._script:
            item = self._script.pop(0)
            if isinstance(item, Exception):
                raise item
            if isinstance(item, ProviderReply):
                return item
            return ProviderReply(item, estimate_tokens(prompt), estimate_tokens(item))
        last = request.messages[-1].content if request.messages else ""
        text = f"[fake answer] {' '.join(last.split())[:120]}"
        return ProviderReply(text, estimate_tokens(prompt), estimate_tokens(text))
