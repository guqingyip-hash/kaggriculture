"""Controlled two-wheat plus two-carrot challenger."""
from main import MIXED_2X2, agent_with_policy

def agent(obs):
    return agent_with_policy(obs, MIXED_2X2)
