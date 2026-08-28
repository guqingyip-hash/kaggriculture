"""V2.1 scale ablation: larger labour, land, and crop capacity.

This candidate isolates production scale from livestock and replay-tape
effects. It is an experiment, not a submission entrypoint.
"""

from dataclasses import replace
from typing import Any

from farm_agent.controller import agent_with_policy
from farm_agent.models import CropPlan, DEADLINE_RESERVATION_EXECUTION, ECONOMIC_V5


POLICY = replace(
    ECONOMIC_V5,
    crops=(
        CropPlan("MELON", 24, 80, 12, 17),
        CropPlan("TOMATO", 14, 50, 8, 18),
        CropPlan("STRAWBERRY", 10, 100, 10, 18),
        CropPlan("WHEAT", 12, 10, 4, 24),
    ),
    max_hands_per_day=12,
    minimum_cash_after_hire=500,
    workload_based_hiring=False,
    land=replace(
        ECONOMIC_V5.land,
        target_quadrants=3,
        minimum_cash_after_purchase=500,
    ),
    operating_cash_reserve=500,
    global_task_scheduling=True,
    persistent_task_bonus=40.0,
    execution=DEADLINE_RESERVATION_EXECUTION,
)


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return agent_with_policy(obs, POLICY)
