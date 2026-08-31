"""Experimental candidate: diverse generator pool with measured priors.

Production's generator offers only ECONOMIC_V5 variants; this entry opens
the livestock and bootstrap families and lets the selector choose with
measured champion-margin priors (FAMILY_MEASURED_PRIOR). Not production:
promotion requires the docs/PROMOTION_GATE.md bar on unseen seeds.
"""

from typing import Any

from farm_agent.models import DEADLINE_RESERVATION_EXECUTION
from farm_agent.optimization import OptimizationConfig, optimization_agent


POLICY_NAME = "DIVERSE_POOL_V1"
CONFIG = OptimizationConfig(
    execution=DEADLINE_RESERVATION_EXECUTION,
    allow_v16_bootstrap=True,
    v16_bootstrap_variant="wheat_only",
    allow_livestock_annuity=True,
)


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return optimization_agent(obs, config=CONFIG)
