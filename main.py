"""Kaggriculture submission entry point and backward-compatible public API."""

from farm_agent.board import (
    crop_positions,
    empty_positions,
    harvestable_positions,
    is_crop,
    manhattan_distance,
    move_toward,
    nearest,
    plan_by_crop,
    positions_matching,
    shed_access_positions,
    unwatered_positions,
)
from farm_agent.controller import AgentState, agent_with_policy
from farm_agent.models import (
    Action,
    BALANCED8_THREE_HANDS,
    CARROT_4,
    MIXED_2X2,
    ROBUST_W4_C2,
    WHEAT_4,
    CropPlan,
    FarmPolicy,
    Position,
    Tile,
    UnitPlan,
)
from farm_agent.planning import (
    assign_unit_actions,
    farmer_action,
    fibonacci_hire_cost,
    market_actions,
    next_crop_to_plant,
    plan_unit_action,
    should_hire,
)

POLICY = BALANCED8_THREE_HANDS


def agent(obs):
    return agent_with_policy(obs, POLICY)


__all__ = [
    "Action", "AgentState", "BALANCED8_THREE_HANDS", "CARROT_4",
    "CropPlan", "FarmPolicy",
    "MIXED_2X2", "POLICY", "Position", "ROBUST_W4_C2", "Tile",
    "UnitPlan", "WHEAT_4", "agent", "agent_with_policy",
    "assign_unit_actions", "crop_positions", "empty_positions",
    "farmer_action", "fibonacci_hire_cost", "harvestable_positions",
    "is_crop", "manhattan_distance", "market_actions", "move_toward",
    "nearest", "next_crop_to_plant", "plan_by_crop", "plan_unit_action",
    "positions_matching", "shed_access_positions", "should_hire",
    "unwatered_positions",
]
