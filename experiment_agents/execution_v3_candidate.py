"""Execution V3 candidate: V2.1 plus chain continuity.

V3 = deadline feasibility + target reservations (V2.1) + the historical V2
carrying-unit exclusion, so a unit that just harvested finishes its
transport chain (DELIVER to the Shed) before taking new field work. Also
benefits from two unconditional execution fixes: global PLANT emission now
checks the seed ledger (the engine atomically rejects over-seeded PLANTs),
and routes that cannot complete before the day-end position reset are never
assigned.
"""

from typing import Any

from farm_agent.models import EXECUTION_V2
from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(execution=EXECUTION_V2)


POLICY_NAME = "EXECUTION_V3"


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return optimization_agent(obs, config=CONFIG)
