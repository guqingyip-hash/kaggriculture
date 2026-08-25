"""Frozen wrapper for the best genome from the first K-004 smoke search."""

from main import CropPlan, FarmPolicy, agent_with_policy

GA_SMOKE_POLICY = FarmPolicy((
    CropPlan("CARROT", 4, 20, 3, 25),
    CropPlan("WHEAT", 4, 10, 2, 20),
))


def agent(obs):
    return agent_with_policy(obs, GA_SMOKE_POLICY)
