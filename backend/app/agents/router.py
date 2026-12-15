"""Step ke `agent` ke hisab se runner chunta hai. Jo agent abhi bana nahi, uska step `default` (simulated) runner chalata hai."""
from collections.abc import Mapping
from typing import Any

from app.graph.runner import StepRunner
from app.manager.plan import PlanStep


class AgentRouter:
    def __init__(self, agents: Mapping[str, StepRunner], default: StepRunner) -> None:
        self._agents = dict(agents)
        self._default = default

    def run(self, step: PlanStep, inputs: dict[str, dict[str, Any]]) -> dict[str, Any]:
        return self._agents.get(step.agent, self._default).run(step, inputs)
