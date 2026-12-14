"""Step chalane wala. Asli agents (Research, Writer...) isi interface ko implement karenge; abhi sirf simulated runner hai."""
import time
from collections.abc import Callable
from typing import Any, Protocol

from app.manager.plan import PlanStep


class StepFailed(Exception):
    """Step nakam hua. `user_message` user ko dikhaya ja sakta hai (andruni tafseel is mein nahi honi chahiye)."""

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message


class StepRunner(Protocol):
    def run(self, step: PlanStep, inputs: dict[str, dict[str, Any]]) -> dict[str, Any]: ...


class SimulatedRunner:
    """Koi AI nahi: sirf wait karta hai aur saaf likhta hai ke ye simulated hai."""

    def __init__(self, seconds: float = 1.0, sleep: Callable[[float], None] = time.sleep) -> None:
        self.seconds = seconds
        self._sleep = sleep

    def run(self, step: PlanStep, inputs: dict[str, dict[str, Any]]) -> dict[str, Any]:
        self._sleep(self.seconds)
        return {"simulated": True, "agent": step.agent, "used_inputs": sorted(inputs)}
