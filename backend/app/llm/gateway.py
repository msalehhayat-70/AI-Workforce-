"""LLM Gateway: har agent ki LLM call isi se guzarti hai. Sirf standard library (DB ka hissa `store.py` mein).

Kaam: (1) budget check call se pehle, (2) waqti errors par retry with backoff, (3) har kamyab call ka usage + cost record,
(4) provider badalna sirf configuration ka masla."""
import logging
import random
import time
from collections.abc import Callable
from decimal import Decimal
from typing import Protocol

from app.llm.errors import BudgetExceeded, RetryableLLMError
from app.llm.models import LLMRequest, LLMResponse, UsageRecord
from app.llm.pricing import PriceTable
from app.llm.providers.base import Provider

log = logging.getLogger("aiw.llm")


class UsageStore(Protocol):
    def budget_and_spent(self, task_id: str) -> tuple[Decimal, Decimal]: ...
    def record(self, usage: UsageRecord) -> None: ...


class LLMGateway:
    def __init__(
        self,
        provider: Provider,
        store: UsageStore,
        prices: PriceTable,
        *,
        default_model: str,
        max_attempts: int = 3,
        backoff_base: float = 1.0,
        max_delay: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        rand: Callable[[], float] = random.random,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self.provider, self.store, self.prices = provider, store, prices
        self.default_model, self.max_attempts = default_model, max_attempts
        self.backoff_base, self.max_delay = backoff_base, max_delay
        self._sleep, self._clock, self._rand = sleep, clock, rand

    def _delay(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, self.max_delay)  # provider ne khud bataya ho to wahi (cap ke andar)
        base = min(self.max_delay, self.backoff_base * 2 ** (attempt - 1))
        return base * (0.5 + self._rand() / 2)  # jitter: sab workers ek saath dobara na takrayein

    def complete(self, request: LLMRequest, *, task_id: str, step_id: str | None = None) -> LLMResponse:
        model = request.model or self.default_model
        budget, spent = self.store.budget_and_spent(task_id)
        if spent >= budget:
            raise BudgetExceeded(spent, budget)  # provider ko call hi nahi jati

        for attempt in range(1, self.max_attempts + 1):
            started = self._clock()
            try:
                reply = self.provider.complete(request, model)
            except RetryableLLMError as exc:
                log.warning(
                    "llm call failed (retryable)",
                    extra={"task_id": task_id, "provider": self.provider.name, "model": model, "attempt": attempt, "error": str(exc)},
                )
                if attempt == self.max_attempts:
                    raise
                self._sleep(self._delay(attempt, exc.retry_after))
                continue
            latency_ms = int((self._clock() - started) * 1000)
            cost = self.prices.cost(model, reply.input_tokens, reply.output_tokens)
            usage = UsageRecord(
                task_id, step_id, self.provider.name, model, reply.input_tokens, reply.output_tokens, cost, latency_ms
            )
            try:
                self.store.record(usage)
            except Exception:
                # Call ho chuki aur paisa lag gaya: jawab zaya na karo, lekin cost gum bhi na ho (logs se wapas milega).
                log.exception("failed to record llm usage", extra={"usage": repr(usage)})
            return LLMResponse(
                reply.text, reply.input_tokens, reply.output_tokens, model, self.provider.name, latency_ms, cost
            )
        raise AssertionError("unreachable")  # loop hamesha return ya raise karta hai
