"""Thin orchestration boundary for the public agent callable."""

from typing import Any

from .models import Action, FarmPolicy
from .memory import memory_for_player
from .economics import market_actions
from .planning import assign_unit_actions
from .state import AgentState
from .validation import validate_submission


def act_with_policy(
    obs: dict[str, Any], state: AgentState, policy: FarmPolicy
) -> dict[str, list[Any]]:
    """Execute one already-selected policy without observing twice."""
    unit_actions: list[Action] = assign_unit_actions(
        tiles=state.tiles,
        positions=state.positions,
        inventories=state.inventories,
        seeds=state.seeds,
        shed=state.shed,
        day=state.day,
        policy=policy,
        prices=state.market_prices,
        hour=state.hour,
        task_queue=memory_for_player(state.player).task_queue,
        execution=policy.execution,
    )
    memory = memory_for_player(state.player)
    opponent_crops = (
        memory.opponent_snapshot.crops if memory.opponent_snapshot else {}
    )
    proposed = {
        "farmer": unit_actions[0],
        "hands": unit_actions[1:],
        "market": market_actions(
            money=state.money,
            shed=state.shed,
            seeds=state.seeds,
            tiles=state.tiles,
            day=state.day,
            hour=state.hour,
            hires_today=state.hires_today,
            policy=policy,
            prices=state.market_prices,
            market_inventory=state.market_inventory,
            carried_inventories=state.inventories,
            unlocked_quadrants=state.unlocked_quadrants,
            opponent_crops=opponent_crops,
        ),
    }
    validated = validate_submission(
        proposed, positions=state.positions, tiles=state.tiles
    )
    return validated


def agent_with_policy(obs: dict[str, Any], policy: FarmPolicy) -> dict[str, list[Any]]:
    state = AgentState.from_observation(obs)
    memory = memory_for_player(state.player)
    memory.observe(obs)
    action = act_with_policy(obs, state, policy)
    memory.record_submission(action)
    return action
