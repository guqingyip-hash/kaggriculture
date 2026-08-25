"""Produce a high-value category the rival currently leaves scarce."""

from farm_agent.controller import agent_with_policy
from experiment_agents.competitive_policies import (CONTINUOUS,
                                                     HIGH_VALUE_LAND2,
                                                     MELON_PRESSURE)
from farm_agent.memory import observe_opponent


def agent(obs):
    rival = observe_opponent(obs)
    melon = rival.crops.get("MELON", 0)
    continuous = rival.crops.get("STRAWBERRY", 0) + rival.crops.get("TOMATO", 0)
    selected = CONTINUOUS if continuous <= melon else MELON_PRESSURE
    if not rival.crops:
        selected = HIGH_VALUE_LAND2
    return agent_with_policy(obs, selected)
