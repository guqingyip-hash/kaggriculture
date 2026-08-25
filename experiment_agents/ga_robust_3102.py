"""Frozen K-004 robust-fitness finalist discovered with EA seed 3102."""

from main import CropPlan, FarmPolicy, agent_with_policy

GA_ROBUST_3102_POLICY = FarmPolicy((
    CropPlan("WHEAT", 4, 10, 4, 24),
    CropPlan("CARROT", 2, 20, 2, 25),
))


def agent(obs):
    return agent_with_policy(obs, GA_ROBUST_3102_POLICY)
