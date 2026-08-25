"""Opponent-aware extended candidate for final validation."""

from farm_agent.adaptive import adaptive_agent


def agent(obs):
    return adaptive_agent(obs)
