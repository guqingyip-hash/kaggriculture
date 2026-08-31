"""Forced market_storage arm: V5 portfolio with hold-and-impact-sorted sells.

Isolates the selling-timing mechanism (minimum_price_ratio 1.15,
impact-sorted order) on the champion-margin coordinate system.
"""

from typing import Any

from farm_agent.models import DEADLINE_RESERVATION_EXECUTION
from farm_agent.optimization import OptimizationConfig, optimization_agent


POLICY_NAME = "MARKET_STORAGE_FORCED"
CONFIG = OptimizationConfig(
    execution=DEADLINE_RESERVATION_EXECUTION,
    forced_candidate_name="market_storage",
)


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return optimization_agent(obs, config=CONFIG)
