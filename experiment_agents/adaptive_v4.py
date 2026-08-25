"""Opponent-aware v4: high return by default, diversified under supply pressure."""

from experiment_agents.competitive_policies import HIGH_VALUE_LAND2
from experiment_agents.land_expansion import LAND_EXPANSION_POLICY
from farm_agent.controller import agent_with_policy
from farm_agent.memory import observe_opponent


def pressured_by_rival(obs) -> bool:
    rival = observe_opponent(obs)
    high_value_supply = sum(
        rival.crops.get(crop, 0)
        for crop in ("MELON", "TOMATO", "STRAWBERRY")
    )
    return rival.crops.get("MELON", 0) >= 8 or high_value_supply >= 16


def agent(obs):
    selected = LAND_EXPANSION_POLICY if pressured_by_rival(obs) else HIGH_VALUE_LAND2
    return agent_with_policy(obs, selected)
