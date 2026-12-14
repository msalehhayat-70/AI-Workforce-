"""Manager handler: request padho -> plan banao -> plan save karo -> (agar runner diya ho) plan ko graph ki tarah chalao.
Asli agents Day 11+ mein judenge; tab tak `SimulatedRunner` steps chalata hai aur result saaf "demo" likha hota hai."""
from collections.abc import Callable
from typing import Any, Protocol

from app.graph.executor import StepSink, run_plan
from app.graph.runner import StepRunner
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


def make_manager_handler(
    planner: PlannerLike,
    store: PlanSink,
    runner: StepRunner | None = None,
    sink_factory: Callable[[Claim], StepSink] | None = None,
    max_parallel: int = 3,
) -> Handler:
    """`runner` aur `sink_factory` dono hon to plan chalta hai; warna sirf plan banta aur save hota hai."""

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
        result: dict[str, Any] = {"demo": True, "steps": len(plan.steps), "plan_source": plan.source}
        if runner is None or sink_factory is None:
            result["message"] = "Plan created. Agents are not connected yet, so the steps were not executed."
            return result
        ctx.checkpoint("Running the plan")
        summary = run_plan(plan, runner, sink_factory(claim), max_parallel=max_parallel, lost=ctx.lost)
        if summary.failed:
            raise PermanentFailure(
                f"{summary.failed} step{'s' if summary.failed != 1 else ''} failed"
                + (f" and {summary.skipped} could not run." if summary.skipped else ".")
            )
        result["message"] = "Plan created and every step was simulated. No real AI agents ran yet."
        result["simulated_steps"] = summary.completed
        result["max_parallel_steps"] = summary.max_concurrent
        return result

    return manager_handler
