"""Execution V3 candidate: V2.1 plus blanket chain continuity.

V3 = deadline feasibility + target reservations (V2.1) + transport
priority (carrying units finish delivery before new field work).
REJECTED by matched evaluation 2026-08-28: lost all 12 pairings against
V2.1 vs the frozen champions (mean 18,278 vs 24,475). Kept as a documented
negative result; see docs/EXPERIMENT_LOG.md. The value-gated successor is
VALUE_GATED_CHAIN_EXECUTION in farm_agent/models.py.
"""

from typing import Any

from farm_agent.models import ExecutionOptions
from farm_agent.optimization import OptimizationConfig, optimization_agent


POLICY_NAME = "EXECUTION_V3"
CONFIG = OptimizationConfig(
    execution=ExecutionOptions(
        feasible_deadlines=True,
        reserve_targets=True,
        transport_priority=True,
    )
)


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return optimization_agent(obs, config=CONFIG)
