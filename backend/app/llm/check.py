"""Provider/key/model/price sahi hain ya nahi, database ke baghair ek chhoti call se check karna."""
from decimal import Decimal

from app.llm.gateway import LLMGateway
from app.llm.models import LLMRequest, UsageRecord


class MemoryStore:
    """Sirf check ke liye: koi database nahi, budget $1."""

    def __init__(self) -> None:
        self.records: list[UsageRecord] = []

    def budget_and_spent(self, task_id: str) -> tuple[Decimal, Decimal]:
        return Decimal("1"), sum((r.cost_usd for r in self.records), Decimal("0"))

    def record(self, usage: UsageRecord) -> None:
        self.records.append(usage)


def run_check(gateway: LLMGateway) -> str:
    r = gateway.complete(
        LLMRequest.user("Reply with the single word: ready", max_tokens=20, temperature=0), task_id="check"
    )
    return (
        f"provider={r.provider} model={r.model} answer={r.text.strip()[:60]!r} "
        f"tokens_in={r.input_tokens} tokens_out={r.output_tokens} cost_usd={r.cost_usd} latency_ms={r.latency_ms}"
    )
