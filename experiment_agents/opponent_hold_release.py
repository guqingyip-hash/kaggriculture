"""Modern opponent: hold inventory for a premium, then liquidate."""

from dataclasses import replace

from farm_agent.controller import agent_with_policy
from farm_agent.models import ECONOMIC_V5

POLICY = replace(
    ECONOMIC_V5,
    selling=replace(
        ECONOMIC_V5.selling,
        minimum_price_ratio=1.15,
        liquidate_from_day=26,
        shed_pressure_limit=95,
    ),
)


def agent(obs):
    return agent_with_policy(obs, POLICY)
