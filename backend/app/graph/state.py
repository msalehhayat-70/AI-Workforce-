"""Shared state: plan ke chalne ke dauran sab steps ka haal. Agents aapas mein seedha baat nahi karte, sirf yahan se parhte likhte hain.

Parallel steps threads mein chalte hain, is liye har tabdeeli lock ke andar hoti hai. Har step sirf apni `step_id` ki key mein likhta hai,
is liye ek dusre ko overwrite nahi kar sakte."""
import threading
from typing import Any

from app.manager.plan import PlanStep


class SharedState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._outputs: dict[str, dict[str, Any]] = {}
        self.completed: set[str] = set()
        self.failed: set[str] = set()
        self.skipped: set[str] = set()

    def complete(self, step_id: str, output: dict[str, Any]) -> None:
        with self._lock:
            self._outputs[step_id] = output
            self.completed.add(step_id)

    def outputs(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return dict(self._outputs)

    def simulated_count(self) -> int:
        """Kitne complete steps ke output mein `simulated: true` hai (yani koi asli agent nahi chala)."""
        with self._lock:
            return sum(1 for o in self._outputs.values() if o.get("simulated") is True)

    def needs_review_count(self) -> int:
        """Kitne complete steps ko QA ne pass nahi kiya (revision limit ke baad bhi)."""
        with self._lock:
            return sum(1 for o in self._outputs.values() if o.get("needs_review") is True)

    def fail(self, step_id: str) -> None:
        with self._lock:
            self.failed.add(step_id)

    def skip(self, step_id: str) -> None:
        with self._lock:
            self.skipped.add(step_id)

    def inputs_for(self, step: PlanStep) -> dict[str, dict[str, Any]]:
        """Step ko sirf un steps ke outputs milte hain jin par wo depend karta hai (kam tokens, kam confusion)."""
        with self._lock:
            return {dep: self._outputs[dep] for dep in step.depends_on if dep in self._outputs}

    def blocked(self, step: PlanStep) -> bool:
        """True agar koi dependency fail ya skip ho chuki hai: ye step kabhi nahi chal sakta."""
        with self._lock:
            return any(d in self.failed or d in self.skipped for d in step.depends_on)

    def ready(self, step: PlanStep) -> bool:
        with self._lock:
            return all(d in self.completed for d in step.depends_on)
