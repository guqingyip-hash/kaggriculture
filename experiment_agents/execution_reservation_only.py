"""Execution ablation: globally reserve assigned task targets only."""

from typing import Any

from farm_agent.models import ExecutionOptions
from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(execution=ExecutionOptions(reserve_targets=True))


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return optimization_agent(obs, config=CONFIG)
