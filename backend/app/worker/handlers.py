"""Task chalane wale handlers. Abhi sirf demo: koi AI agent nahi chalta, bas queue/worker ka poora raasta nazar aata hai.
Day 9+ mein yahan asli Manager/agent graph lagega."""
import time
from collections.abc import Callable
from typing import Any

from app.worker.runner import Claim, Handler, TaskContext

DEMO_STEPS = (
    "Reading the request",
    "Planning the work",
    "Simulating the agents' work",
    "Writing the demo summary",
)


def make_demo_handler(step_seconds: float, sleep: Callable[[float], None] = time.sleep) -> Handler:
    def demo_handler(claim: Claim, ctx: TaskContext) -> dict[str, Any]:
        for step in DEMO_STEPS:
            ctx.checkpoint(step)
            sleep(step_seconds)
        return {
            "demo": True,
            "message": "This is a simulated run. No AI agents were executed yet.",
            "request_characters": len(claim.request),
        }

    return demo_handler
