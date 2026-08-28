"""Gate 2.5 experiment: allow capital_conservative only on day 0."""

from farm_agent.optimization import OptimizationConfig, optimization_agent

POLICY_NAME = "K010_EARLY_CAPITAL_CONSERVATIVE_ONLY"


def agent(obs):
    return optimization_agent(obs, config=OptimizationConfig(conservative_last_day=0))
