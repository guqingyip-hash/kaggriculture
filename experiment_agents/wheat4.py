"""Controlled four-wheat challenger."""
from main import WHEAT_4, agent_with_policy

def agent(obs):
    return agent_with_policy(obs, WHEAT_4)
