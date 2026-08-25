"""Compete in the product category visibly favored by the rival."""

from farm_agent.controller import agent_with_policy
from experiment_agents.competitive_policies import (CONTINUOUS,
                                                     HIGH_VALUE_LAND2,
                                                     MELON_PRESSURE)
from farm_agent.memory import observe_opponent


def agent(obs):
    rival = observe_opponent(obs)
    if rival.crops.get("MELON", 0) >= 8:
        selected = MELON_PRESSURE
    elif rival.crops.get("STRAWBERRY", 0) + rival.crops.get("TOMATO", 0) >= 8:
        selected = CONTINUOUS
    else:
        selected = HIGH_VALUE_LAND2
    return agent_with_policy(obs, selected)
