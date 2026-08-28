"""Candidate: harvest each selected crop one day earlier, nothing else."""

from farm_agent.optimization import OptimizationConfig, optimization_agent


POLICY_NAME = "HARVEST_ONE_DAY_EARLY"
CONFIG = OptimizationConfig(harvest_age_offset=-1)


def agent(obs):
    return optimization_agent(obs, config=CONFIG)
