"""Controlled four-carrot challenger."""
from main import CARROT_4, agent_with_policy

def agent(obs):
    return agent_with_policy(obs, CARROT_4)
