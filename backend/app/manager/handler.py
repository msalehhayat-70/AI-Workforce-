"""Manager handler: request padho -> plan banao -> plan save karo -> (agar runner diya ho) plan ko graph ki tarah chalao.
Asli agents Day 11+ mein judenge; tab tak `SimulatedRunner` steps chalata hai aur result saaf "demo" likha hota hai."""
from collections.abc import Callable
from typing import Any, Protocol

from app.delivery.message import pick_deliverable
from app.graph.executor import StepSink, run_plan
from app.graph.runner import StepRunner
from app.llm.errors import BudgetExceeded, LLMAuthError, LLMRequestError, LLMResponseError, ProviderNotConfigured
from app.manager.plan import Plan
from app.manager.planner import PlanError
from app.worker.runner import Claim, Handler, PermanentFailure, TaskAborted, TaskContext

# Dobara koshish se kuch nahi badlega: task seedha failed (user ko saaf wajah)
PERMANENT = (BudgetExceeded, LLMAuthError, LLMRequestError, LLMResponseError, ProviderNotConfigured, PlanError)


class PlannerLike(Protocol):
    def plan(self, request: str, *, task_id: str) -> Plan: ...  # asli Planner ke paas ek optional `has_data_file` bhi hai


class FileCheck(Protocol):
    def for_task(self, task_id: str) -> Any: ...


class ResumeLike(Protocol):
    def load(self, claim: Claim) -> Any: ...  # ResumePoint ya None


class PlanSink(Protocol):
    def save(self, claim: Claim, plan: Plan) -> bool: ...


def make_manager_handler(
    planner: PlannerLike,
    store: PlanSink,
    runner: StepRunner | None = None,
    sink_factory: Callable[[Claim], StepSink] | None = None,
    max_parallel: int = 3,
    runner_factory: Callable[[Claim, Plan], StepRunner] | None = None,
    files: FileCheck | None = None,
    resume: ResumeLike | None = None,
) -> Handler:
    """`runner` (ya task-wise `runner_factory`) aur `sink_factory` hon to plan chalta hai; warna sirf plan banta aur save hota hai."""

    def manager_handler(claim: Claim, ctx: TaskContext) -> dict[str, Any]:
        ctx.checkpoint("Reading the request")
        point = resume.load(claim) if resume is not None else None  # pehle ka plan aur complete steps (crash/retry): nayi plan nahi banti
        if point is not None:
            plan = point.plan
            ctx.checkpoint("Resuming the plan")
        else:
            ctx.checkpoint("Planning the work")
            try:
                if files is not None and files.for_task(claim.id) is not None:
                    plan = planner.plan(claim.request, task_id=claim.id, has_data_file=True)  # kwarg sirf file hone par: purane planners chalte rahen
                else:
                    plan = planner.plan(claim.request, task_id=claim.id)
            except PERMANENT as exc:
                raise PermanentFailure(getattr(exc, "user_message", None) or "Planning failed.") from exc
            ctx.checkpoint("Saving the plan")
            if not store.save(claim, plan):
                raise TaskAborted(claim.id)
        result: dict[str, Any] = {"demo": True, "steps": len(plan.steps), "plan_source": plan.source}
        if (runner is None and runner_factory is None) or sink_factory is None:
            result["message"] = "Plan created. Agents are not connected yet, so the steps were not executed."
            return result
        ctx.checkpoint("Running the plan")
        step_runner = runner_factory(claim, plan) if runner_factory is not None else runner
        assert step_runner is not None
        summary = run_plan(plan, step_runner, sink_factory(claim), max_parallel=max_parallel, lost=ctx.lost, done=point.done if point is not None else None)
        if summary.failed:
            raise PermanentFailure(
                f"{summary.failed} step{'s' if summary.failed != 1 else ''} failed"
                + (f" and {summary.skipped} could not run." if summary.skipped else ".")
            )
        real = summary.completed - summary.simulated
        result["demo"] = summary.simulated > 0  # jab tak koi step simulated hai, result "demo" hai
        result["simulated_steps"] = summary.simulated
        result["real_steps"] = real
        result["needs_review"] = summary.needs_review
        if real == 0:
            result["message"] = "Plan created and every step was simulated. No real AI agents ran yet."
        elif summary.simulated == 0:
            result["message"] = f"Plan created and all {real} steps ran."
        else:
            result["message"] = (
                f"Plan created. {real} step{'s' if real != 1 else ''} ran for real; "
                f"{summary.simulated} {'were' if summary.simulated != 1 else 'was'} simulated because those agents are not connected yet."
            )
        if summary.needs_review:
            result["message"] += f" {summary.needs_review} step{'s' if summary.needs_review != 1 else ''} did not pass the quality check and need{'' if summary.needs_review != 1 else 's'} your review."
        if summary.resumed:
            result["resumed_steps"] = summary.resumed
            result["message"] += f" {summary.resumed} step{'s' if summary.resumed != 1 else ''} finished earlier and {'were' if summary.resumed != 1 else 'was'} not run again."
        result["max_parallel_steps"] = summary.max_concurrent
        deliverable = pick_deliverable([s.id for s in plan.steps], summary.outputs or {})
        if deliverable is not None:
            result["deliverable"] = deliverable  # queue ise nikal kar approval banati hai (user ne delivery chuni ho to)
        return result

    return manager_handler
