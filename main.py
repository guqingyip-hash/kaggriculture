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
from farm_agent.adaptive import (
    STRATEGIES,
    StrategyDecision,
    adaptive_agent,
    desired_strategy,
    select_strategy,
)
from farm_agent.controller import act_with_policy, agent_with_policy
from farm_agent.economics import (
    fibonacci_hire_cost,
    market_actions,
    should_hire,
)
from farm_agent.memory import (
    EpisodeMemory,
    OpponentChange,
    OpponentSnapshot,
    memory_for_player,
    observe_opponent,
    opponent_change,
)
from farm_agent.models import (
    Action,
    BALANCED8_THREE_HANDS,
    ECONOMIC_V5,
    ECONOMIC_GOOSE,
    CARROT_4,
    MIXED_2X2,
    ROBUST_W4_C2,
    WHEAT_4,
    CropPlan,
    AnimalPlan,
    FertilizerPlan,
    FarmPolicy,
    LandPlan,
    SellingPlan,
    Position,
    Tile,
    UnitPlan,
)
from farm_agent.optimization import optimization_agent, optimization_decision
from farm_agent.planning import (
    assign_unit_actions,
    farmer_action,
    next_crop_to_plant,
    plan_unit_action,
)
from farm_agent.routing import next_route_action
from farm_agent.state import AgentState
from farm_agent.validation import (
    validate_market_actions,
    validate_submission,
    validate_unit_action,
)

POLICY_NAME = "K009_OPTIMIZATION_V5"
POLICY = ECONOMIC_V5


def agent(obs):
    """Run the promoted daily candidate-plan selector and execution policy."""
    return optimization_agent(obs)


__all__ = [
    "Action", "AgentState", "AnimalPlan", "BALANCED8_THREE_HANDS", "CARROT_4",
    "EpisodeMemory", "OpponentChange", "OpponentSnapshot",
    "CropPlan", "FarmPolicy", "LandPlan",
    "ECONOMIC_GOOSE", "ECONOMIC_V5", "FertilizerPlan", "MIXED_2X2", "POLICY", "POLICY_NAME", "Position", "ROBUST_W4_C2", "SellingPlan", "Tile",
    "STRATEGIES", "StrategyDecision", "UnitPlan", "WHEAT_4", "act_with_policy",
    "adaptive_agent", "agent", "agent_with_policy", "optimization_agent",
    "optimization_decision",
    "assign_unit_actions", "crop_positions", "empty_positions",
    "farmer_action", "fibonacci_hire_cost", "harvestable_positions",
    "is_crop", "manhattan_distance", "market_actions", "move_toward",
    "memory_for_player", "nearest", "next_crop_to_plant", "next_route_action",
    "desired_strategy", "observe_opponent", "opponent_change", "select_strategy",
    "plan_by_crop", "plan_unit_action",
    "positions_matching", "shed_access_positions", "should_hire",
    "unwatered_positions", "validate_market_actions", "validate_submission",
    "validate_unit_action",
]
