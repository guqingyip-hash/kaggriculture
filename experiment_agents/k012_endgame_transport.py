"""Candidate: reserve carrying workers for delivery during days 28-29."""

from farm_agent.models import ExecutionOptions
from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(
    execution=ExecutionOptions(transport_priority_from_day=28)
)


POLICY_NAME = "K012_ENDGAME_TRANSPORT_D28"


def agent(obs):
    return optimization_agent(obs, config=CONFIG)
