"""Task chalane wale handlers. Abhi sirf demo: koi AI agent nahi chalta, bas queue/worker/gateway ka poora raasta nazar aata hai.
Day 9+ mein yahan asli Manager/agent graph lagega."""
import time
from collections.abc import Callable
from typing import Any

from app.llm.errors import LLMAuthError, LLMError, LLMRequestError, LLMResponseError, ProviderNotConfigured, BudgetExceeded
from app.llm.gateway import LLMGateway
from app.llm.models import LLMRequest
from app.worker.runner import Claim, Handler, PermanentFailure, TaskContext

DEMO_STEPS = (
    "Reading the request",
    "Planning the work",
    "Simulating the agents' work",
    "Writing the demo summary",
)
LLM_STEP = "Writing the demo summary"
# Dobara koshish se kuch nahi badlega: task seedha failed (user ko saaf wajah)
PERMANENT = (BudgetExceeded, LLMAuthError, LLMRequestError, LLMResponseError, ProviderNotConfigured)


def make_demo_handler(
    step_seconds: float,
    gateway: LLMGateway | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Handler:
    def demo_handler(claim: Claim, ctx: TaskContext) -> dict[str, Any]:
        result: dict[str, Any] = {
            "demo": True,
            "message": "This is a simulated run. No AI agents were executed yet.",
            "request_characters": len(claim.request),
        }
        for step in DEMO_STEPS:
            ctx.checkpoint(step)
            if step == LLM_STEP and gateway is not None:
                try:
                    reply = gateway.complete(
                        LLMRequest.user(
                            f"Restate this task in one short sentence:\n\n{claim.request[:2000]}",
                            system="You restate business tasks in one short sentence. Do not add anything else.",
                            max_tokens=120,
                        ),
                        task_id=claim.id,
                    )
                except PERMANENT as exc:
                    raise PermanentFailure(exc.user_message) from exc
                except LLMError:
                    raise  # waqti error (retries ke baad bhi): task-level retry
                result["summary"] = reply.text
                result["llm"] = {
                    "provider": reply.provider,
                    "model": reply.model,
                    "input_tokens": reply.input_tokens,
                    "output_tokens": reply.output_tokens,
                    "cost_usd": str(reply.cost_usd),
                }
            sleep(step_seconds)
        return result

    return demo_handler
