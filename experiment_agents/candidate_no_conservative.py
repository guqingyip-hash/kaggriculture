"""Gate 2.5 experiment: never offer the failed conservative candidate."""

from farm_agent.optimization import OptimizationConfig, optimization_agent

POLICY_NAME = "K010_NO_CAPITAL_CONSERVATIVE"


def agent(obs):
    return optimization_agent(obs, config=OptimizationConfig(conservative_last_day=-1))
