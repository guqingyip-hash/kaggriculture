"""K-006 challenger: price-aware selling, fertilizer, and one goose chain."""

from farm_agent.controller import agent_with_policy
from farm_agent.models import ECONOMIC_GOOSE


def agent(obs):
    return agent_with_policy(obs, ECONOMIC_GOOSE)
