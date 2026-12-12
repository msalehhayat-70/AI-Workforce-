"""Manager handler: request padho -> plan banao -> plan save karo. Agents Day 10+ mein judenge, is liye steps abhi chalte nahi
aur task ek saaf, imandar demo result ke saath complete hota hai."""
from typing import Any, Protocol

from app.llm.errors import BudgetExceeded, LLMAuthError, LLMRequestError, LLMResponseError, ProviderNotConfigured
from app.manager.plan import Plan
from app.manager.planner import PlanError
from app.worker.runner import Claim, Handler, PermanentFailure, TaskAborted, TaskContext

# Dobara koshish se kuch nahi badlega: task seedha failed (user ko saaf wajah)
PERMANENT = (BudgetExceeded, LLMAuthError, LLMRequestError, LLMResponseError, ProviderNotConfigured, PlanError)


class PlannerLike(Protocol):
    def plan(self, request: str, *, task_id: str) -> Plan: ...


class PlanSink(Protocol):
    def save(self, claim: Claim, plan: Plan) -> bool: ...


def make_manager_handler(planner: PlannerLike, store: PlanSink) -> Handler:
    def manager_handler(claim: Claim, ctx: TaskContext) -> dict[str, Any]:
        ctx.checkpoint("Reading the request")
        ctx.checkpoint("Planning the work")
        try:
            plan = planner.plan(claim.request, task_id=claim.id)
        except PERMANENT as exc:
            raise PermanentFailure(getattr(exc, "user_message", None) or "Planning failed.") from exc
        ctx.checkpoint("Saving the plan")
        if not store.save(claim, plan):
            raise TaskAborted(claim.id)
        return {
            "demo": True,
            "message": "Plan created. Agents are not connected yet, so the steps were not executed.",
            "steps": len(plan.steps),
            "plan_source": plan.source,
        }

    return manager_handler
