"""Frozen K-004 robust-fitness finalist discovered with EA seed 3103."""

from main import CropPlan, FarmPolicy, agent_with_policy

GA_ROBUST_3103_POLICY = FarmPolicy((
    CropPlan("CARROT", 4, 20, 3, 26),
    CropPlan("WHEAT", 4, 10, 2, 24),
))


def agent(obs):
    return agent_with_policy(obs, GA_ROBUST_3103_POLICY)
