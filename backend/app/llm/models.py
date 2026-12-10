"""LLM gateway ke common types. Sirf standard library."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMRequest:
    messages: tuple[Message, ...]
    system: str | None = None
    max_tokens: int = 1024
    temperature: float = 0.2
    model: str | None = None  # None = gateway ka default model

    @classmethod
    def user(cls, text: str, *, system: str | None = None, **kw) -> "LLMRequest":
        return cls(messages=(Message("user", text),), system=system, **kw)


@dataclass(frozen=True)
class ProviderReply:
    """Provider se seedha aaya jawab (cost aur latency gateway lagata hai)."""

    text: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    provider: str
    latency_ms: int
    cost_usd: Decimal


@dataclass(frozen=True)
class UsageRecord:
    task_id: str
    step_id: str | None
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    latency_ms: int
