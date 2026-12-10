from typing import Protocol

from app.llm.models import LLMRequest, ProviderReply


class Provider(Protocol):
    name: str

    def complete(self, request: LLMRequest, model: str) -> ProviderReply: ...
