"""Experimental daily optimization-agent entry point."""

from dataclasses import replace
from typing import Any

from .controller import act_with_policy
from .memory import memory_for_player
from .state import AgentState
from .strategy import generate_candidate_plans, select_candidate_plan


def optimization_decision(obs: dict[str, Any]):
    """Return action plus the selected plan and all scored alternatives."""
    state = AgentState.from_observation(obs)
    memory = memory_for_player(state.player)
    memory.observe(obs)
    opponent_crops = (
        memory.opponent_snapshot.crops if memory.opponent_snapshot else {}
    )
    plans = generate_candidate_plans(state, opponent_crops=opponent_crops)
    by_name = {plan.name: plan for plan in plans}
    if memory.strategic_plan_day != state.day:
        selected = select_candidate_plan(plans)
        memory.strategic_plan_day = state.day
        memory.strategic_plan_name = selected.name
        memory.strategic_plan_scores = {
            plan.name: round(plan.total_score, 4) for plan in plans
        }
    else:
        selected = by_name.get(
            memory.strategic_plan_name, select_candidate_plan(plans)
        )
    execution_policy = replace(
        selected.policy,
        global_task_scheduling=True,
        persistent_task_bonus=40.0,
    )
    action = act_with_policy(obs, state, execution_policy)
    memory.record_submission(action)
    return action, selected, plans, state


def optimization_agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    action, _, _, _ = optimization_decision(obs)
    return action
