"""Execution V2 candidate; production ``main.py`` remains unchanged."""

from typing import Any

from farm_agent.models import EXECUTION_V2
from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(execution=EXECUTION_V2)


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return optimization_agent(obs, config=CONFIG)
