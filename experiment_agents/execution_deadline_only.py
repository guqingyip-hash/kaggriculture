"""Execution ablation: deadline feasibility only."""

from typing import Any

from farm_agent.models import DEADLINE_ONLY_EXECUTION
from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(execution=DEADLINE_ONLY_EXECUTION)


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return optimization_agent(obs, config=CONFIG)
