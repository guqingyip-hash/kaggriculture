"""Experimental 3-day committed strategic selector; not a submission entrypoint."""

from farm_agent.optimization import OptimizationConfig, optimization_agent


POLICY_NAME = "COMMITTED_OPTIMIZER_3D"
CONFIG = OptimizationConfig(
    commitment_days=3,
    minimum_switch_improvement=500.0,
)


def agent(obs):
    return optimization_agent(obs, config=CONFIG)
