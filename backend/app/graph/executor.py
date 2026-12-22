"""Plan ko graph ki tarah chalata hai: jo step ready hai (uski saari dependencies complete) wo foran chalta hai, doosre steps ka intezar
kiye baghair, `max_parallel` tak ek saath. Koi step fail ho to us par depend karne wale steps skip hote hain; baqi independent
branches chalti rehti hain.

Ye LangGraph nahi hai: LangGraph is environment mein install nahi ho saka, is liye chhota dependency-free executor banaya gaya jo yahan
asal threads ke saath test hota hai. Interface (`StepRunner`, `StepSink`) aise hain ke baad mein LangGraph isay wrap kar sake."""
import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Any, Protocol

from app.graph.runner import StepFailed, StepRunner
from app.graph.state import SharedState
from app.manager.plan import Plan, PlanStep
from app.worker.runner import TaskAborted

log = logging.getLogger("aiw.graph")
POLL_SECONDS = 0.5  # lambe steps ke dauran bhi cancel/lease-loss itni der mein nazar aa jaye


class StepSink(Protocol):
    """Steps ka haal kahin likhne wala (database). False wapas aaye to task ab hamara nahi: executor ruk jata hai."""

    def started(self, step: PlanStep) -> bool: ...
    def finished(self, step: PlanStep, output: dict[str, Any]) -> bool: ...
    def failed(self, step: PlanStep, error: str) -> bool: ...
    def skipped(self, step: PlanStep, reason: str) -> bool: ...


@dataclass(frozen=True)
class RunSummary:
    completed: int
    failed: int
    skipped: int
    max_concurrent: int
    simulated: int = 0  # completed steps jo simulated the
    needs_review: int = 0  # completed steps jin ka QA revision limit ke baad bhi fail raha
    resumed: int = 0  # steps jo pehle se complete the (resume) aur dobara nahi chale
    outputs: dict[str, dict[str, Any]] | None = None  # sab complete steps ke outputs (deliverable chunne ke liye)


def _run_one(runner: StepRunner, step: PlanStep, inputs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return runner.run(step, inputs)


def run_plan(
    plan: Plan, runner: StepRunner, sink: StepSink, *, max_parallel: int = 3, lost: Any = None, done: dict[str, dict[str, Any]] | None = None
) -> RunSummary:
    """`lost`: threading.Event-jaisa (is_set()). Set ho to TaskAborted.
    `done`: resume par pehle se complete steps ke outputs: unhein dobara nahi chalaya jata, bas unke outputs dependents ko milte hain."""
    state = SharedState()
    known = {s.id for s in plan.steps}
    resumed = {k: v for k, v in (done or {}).items() if k in known}
    for key, output in resumed.items():
        state.complete(key, output)
    pending: dict[str, PlanStep] = {s.id: s for s in plan.steps if s.id not in resumed}  # plan ke order mein
    running: dict[Future[dict[str, Any]], PlanStep] = {}
    peak = 0
    workers = max(1, max_parallel)

    def check_lost() -> None:
        if lost is not None and lost.is_set():
            raise TaskAborted("lost")

    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="aiw-step")
    try:
        while pending or running:
            check_lost()
            # 1. jin steps ki dependency fail/skip hui unhein skip karo (chain mein: ek pass kai level skip kar deta hai)
            progressed = True
            while progressed:
                progressed = False
                for step in list(pending.values()):
                    if state.blocked(step):
                        if not sink.skipped(step, "A step it depends on did not finish."):
                            raise TaskAborted(step.id)
                        state.skip(step.id)
                        del pending[step.id]
                        progressed = True
            # 2. ready steps shuru karo (jagah ho to)
            for step in list(pending.values()):
                if len(running) >= workers:
                    break
                if state.ready(step):
                    if not sink.started(step):
                        raise TaskAborted(step.id)
                    del pending[step.id]
                    running[pool.submit(_run_one, runner, step, state.inputs_for(step))] = step
                    peak = max(peak, len(running))
            if not running:
                if pending:  # validated plan mein ye nahi hona chahiye (cycle ya missing dependency)
                    raise RuntimeError(f"steps stuck: {sorted(pending)}")
                break
            # 3. kisi ek ke khatam hone ka intezar (timeout se cancel jaldi pakra jata hai)
            done, _ = wait(running, timeout=POLL_SECONDS, return_when=FIRST_COMPLETED)
            for fut in done:
                step = running.pop(fut)
                try:
                    output = fut.result()
                except TaskAborted:
                    raise
                except Exception as exc:
                    message = exc.user_message if isinstance(exc, StepFailed) else "The step failed."
                    if not isinstance(exc, StepFailed):
                        log.exception("step crashed", extra={"step": step.id, "agent": step.agent})
                    if not sink.failed(step, message):
                        raise TaskAborted(step.id) from exc
                    state.fail(step.id)
                    continue
                if not sink.finished(step, output):
                    raise TaskAborted(step.id)
                state.complete(step.id, output)
        check_lost()
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    return RunSummary(len(state.completed), len(state.failed), len(state.skipped), peak, state.simulated_count(), state.needs_review_count(), len(resumed), state.outputs())
