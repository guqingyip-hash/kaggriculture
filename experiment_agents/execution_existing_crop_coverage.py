"""Candidate: preserve water/harvest work after a daily portfolio switch."""

from farm_agent.optimization import OptimizationConfig, optimization_agent


POLICY_NAME = "EXISTING_CROP_COVERAGE_CANDIDATE"
CONFIG = OptimizationConfig(maintain_existing_crops=True)


def agent(obs):
    return optimization_agent(obs, config=CONFIG)
