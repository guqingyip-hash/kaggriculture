"""K-009 wrapper for the promoted, package-owned V5 policy."""

from farm_agent.controller import agent_with_policy
from farm_agent.models import ECONOMIC_V5


POLICY_NAME = "ECONOMIC_V5"
V5_POLICY = ECONOMIC_V5


def agent(obs):
    return agent_with_policy(obs, V5_POLICY)
