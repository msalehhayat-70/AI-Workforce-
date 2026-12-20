"""Worker ka dimagh: claim, chalana, retry. Sirf standard library, taake DB ke baghair (fake queue ke saath) test ho sake.

Queue ka asal (database wala) hissa `app/worker/queue.py` mein hai.
"""
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

log = logging.getLogger("aiw.worker")


@dataclass(frozen=True)
class Claim:
    id: str
    user_id: str
    title: str
    request: str
    attempt: int  # fencing token (tasks.attempts): kabhi reset nahi hota
    run_attempt: int | None = None  # is round ki koshish (attempts - attempt_base). None (purane tests) = attempt

    @property
    def tries(self) -> int:
        return self.attempt if self.run_attempt is None else self.run_attempt


class PermanentFailure(Exception):
    """Handler batata hai ke dobara koshish bekaar hai (budget khatam, API key ghalat...). Task seedha `failed` hota hai.
    `user_message` user ko dikhaya jata hai, is mein internal tafseel nahi honi chahiye."""

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message


class TaskAborted(Exception):
    """Task ab is worker ka nahi raha (cancel hua ya lease kisi aur ko mil gayi). Worker chupchap ruk jata hai."""


class QueueOps(Protocol):
    def fail_exhausted(self) -> list[str]: ...
    def claim_next(self) -> Claim | None: ...
    def mark_running(self, claim: Claim) -> bool: ...
    def heartbeat(self, claim: Claim, message: str | None = None) -> bool: ...
    def complete(self, claim: Claim, result: dict[str, Any]) -> bool: ...
    def requeue(self, claim: Claim, reason: str) -> bool: ...
    def fail(self, claim: Claim, error: str) -> bool: ...


class TaskContext:
    """Handler ko milta hai. `checkpoint()` lease barhata hai aur batata hai ke task abhi bhi hamara hai."""

    def __init__(self, queue: QueueOps, claim: Claim) -> None:
        self._queue = queue
        self.claim = claim
        self.lost = threading.Event()  # background heartbeat ne dekha ke task ab hamara nahi raha

    def checkpoint(self, message: str | None = None) -> None:
        if self.lost.is_set() or not self._queue.heartbeat(self.claim, message):
            raise TaskAborted(self.claim.id)


class _Heartbeat:
    """Handler ke chalte hue lease barhata rehta hai, taake lambi LLM call ke dauran doosra worker task na utha le."""

    def __init__(self, queue: QueueOps, ctx: TaskContext, interval: float) -> None:
        self._queue, self._ctx, self._interval = queue, ctx, interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name=f"heartbeat-{ctx.claim.id[:8]}", daemon=True)

    def _run(self) -> None:
        while not self._stop.wait(self._interval):
            try:
                if not self._queue.heartbeat(self._ctx.claim):
                    self._ctx.lost.set()
                    return
            except Exception:  # DB ka waqti masla: agli dafa dobara koshish, lease abhi baqi hai
                log.exception("heartbeat failed", extra={"task_id": self._ctx.claim.id})

    def __enter__(self) -> "_Heartbeat":
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=5)


Handler = Callable[[Claim, TaskContext], dict[str, Any]]


class Worker:
    def __init__(
        self,
        queue: QueueOps,
        handler: Handler,
        *,
        max_attempts: int,
        poll_seconds: float,
        heartbeat_seconds: float | None = None,
    ) -> None:
        self.queue = queue
        self.handler = handler
        self.max_attempts = max_attempts
        self.poll_seconds = poll_seconds
        self.heartbeat_seconds = heartbeat_seconds  # None = background heartbeat band (handler khud checkpoint kare)

    def run_once(self) -> bool:
        """Ek task ka kaam. True agar koi task mila (chahe cancel ho gaya), False agar queue khali thi."""
        for task_id in self.queue.fail_exhausted():
            log.warning("task failed after worker stopped repeatedly", extra={"task_id": task_id})
        claim = self.queue.claim_next()
        if claim is None:
            return False
        log.info("task claimed", extra={"task_id": claim.id, "attempt": claim.attempt})
        if not self.queue.mark_running(claim):
            log.info("task no longer ours before start (cancelled?)", extra={"task_id": claim.id})
            return True
        ctx = TaskContext(self.queue, claim)
        try:
            if self.heartbeat_seconds:
                with _Heartbeat(self.queue, ctx, self.heartbeat_seconds):
                    result = self.handler(claim, ctx)
            else:
                result = self.handler(claim, ctx)
            if ctx.lost.is_set():
                raise TaskAborted(claim.id)  # handler ke chalte hue task cancel/takeover ho gaya: result na likho
        except TaskAborted:
            log.info("task aborted (cancelled or lease lost)", extra={"task_id": claim.id})
            return True
        except PermanentFailure as exc:
            log.warning("task failed permanently", extra={"task_id": claim.id, "reason": exc.user_message})
            self.queue.fail(claim, exc.user_message)
            return True
        except Exception as exc:  # handler ki koi bhi ghalti worker ko girana nahi chahiye
            log.exception("task handler failed", extra={"task_id": claim.id, "attempt": claim.attempt})
            reason = f"{type(exc).__name__}"
            if claim.tries < self.max_attempts:
                self.queue.requeue(claim, reason)
            else:
                self.queue.fail(claim, "The task failed after several attempts.")
            return True
        if not self.queue.complete(claim, result):
            log.info("result discarded, task no longer ours", extra={"task_id": claim.id})
        return True

    def run_forever(self, stop: threading.Event) -> None:
        log.info("worker started", extra={"poll_seconds": self.poll_seconds, "max_attempts": self.max_attempts})
        while not stop.is_set():
            try:
                busy = self.run_once()
            except Exception:  # DB down wagera: log karo, thori der ruko, dobara koshish
                log.exception("worker loop error")
                busy = False
            if not busy:
                stop.wait(self.poll_seconds)
        log.info("worker stopped")
