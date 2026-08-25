"""Interpretable opponent-aware strategy selection with hysteresis."""

from dataclasses import dataclass
from typing import Any

from .controller import act_with_policy
from .memory import EpisodeMemory, memory_for_player
from .models import AnimalPlan, CropPlan, FarmPolicy, FertilizerPlan, SellingPlan
from .state import AgentState


def _policy(
    wheat: int, carrot: int, *, max_hands: int = 3,
    minimum_cash: int = 500, hiring_stop: int = 27,
    last_planting_shift: int = 0,
) -> FarmPolicy:
    return FarmPolicy(
        crops=(
            CropPlan("WHEAT", wheat, 10, 2, 26 + last_planting_shift),
            CropPlan("CARROT", carrot, 20, 3, 25 + last_planting_shift),
        ),
        max_hands_per_day=max_hands,
        minimum_cash_after_hire=minimum_cash,
        last_hiring_day=hiring_stop,
        selling=SellingPlan(
            minimum_price_ratio=0.0,
            liquidate_from_day=27,
            shed_pressure_limit=80,
        ),
        fertilizer=FertilizerPlan(enabled=False),
        animal=AnimalPlan(
            target_count=1,
            last_purchase_day=18,
            care=True,
            collect_fertilizer=True,
        ),
    )


STRATEGIES: dict[str, FarmPolicy] = {
    "EXTENDED": _policy(4, 4),
    "WHEAT_COUNTER": _policy(6, 2),
    "CARROT_COUNTER": _policy(2, 6),
    "RECOVERY": _policy(4, 4, max_hands=4, minimum_cash=200),
    "ENDGAME": _policy(
        4, 4, max_hands=0, minimum_cash=1500,
        hiring_stop=26, last_planting_shift=-2,
    ),
}


@dataclass(frozen=True)
class StrategyDecision:
    desired: str
    selected: str
    reason: str


def desired_strategy(state: AgentState, memory: EpisodeMemory) -> tuple[str, str]:
    opponent = memory.opponent_snapshot
    if state.day >= 27:
        return "ENDGAME", "season_end"
    if opponent is None:
        return "EXTENDED", "no_opponent_snapshot"
    money_gap = state.money - opponent.money
    if state.day >= 5 and money_gap <= -1500:
        return "RECOVERY", "money_deficit"
    wheat = opponent.crops.get("WHEAT", 0)
    carrot = opponent.crops.get("CARROT", 0)
    if carrot >= wheat + 2:
        return "WHEAT_COUNTER", "opponent_carrot_pressure"
    if wheat >= carrot + 2:
        return "CARROT_COUNTER", "opponent_wheat_pressure"
    return "EXTENDED", "balanced_or_unknown_opponent"


def select_strategy(state: AgentState, memory: EpisodeMemory) -> StrategyDecision:
    desired, reason = desired_strategy(state, memory)
    selected = memory.confirm_strategy(
        desired,
        confirmations=3,
        immediate=(desired == "ENDGAME"),
    )
    return StrategyDecision(desired, selected, reason)


def adaptive_agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    state = AgentState.from_observation(obs)
    memory = memory_for_player(state.player)
    memory.observe(obs)
    decision = select_strategy(state, memory)
    action = act_with_policy(obs, state, STRATEGIES[decision.selected])
    memory.record_submission(action)
    return action
