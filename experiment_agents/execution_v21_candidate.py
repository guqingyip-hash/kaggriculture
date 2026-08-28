"""Execution V2.1 candidate selected by component ablation.

The candidate keeps deadline feasibility and global target reservations, but
does not force every carrying unit to return to the Shed. The latter produced
a severe worst-case loss in the matched ablation pool.
"""

from typing import Any

from farm_agent.models import DEADLINE_RESERVATION_EXECUTION
from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(execution=DEADLINE_RESERVATION_EXECUTION)


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return optimization_agent(obs, config=CONFIG)
