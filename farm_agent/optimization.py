"""Daily optimization-agent entry point with explicit configuration."""

from dataclasses import dataclass, replace
from typing import Any

from .controller import act_with_policy
from .memory import memory_for_player
from .models import DEFAULT_EXECUTION, ExecutionOptions
from .plan_contract import choose_committed_plan, compile_daily_task_budget
from .state import AgentState
from .strategy import (
    adjust_harvest_ages,
    generate_candidate_plans,
    maintain_existing_crop_coverage,
    select_candidate_plan,
)


@dataclass(frozen=True)
class OptimizationConfig:
    """Selector and executor controls for one reproducible agent variant."""

    conservative_last_day: int | None = None
    execution: ExecutionOptions = DEFAULT_EXECUTION
    commitment_days: int = 0
    minimum_switch_improvement: float = 0.0
    maintain_existing_crops: bool = False
    harvest_age_offset: int = 0
    allow_v16_bootstrap: bool = False
    v16_bootstrap_variant: str = "full"
    allow_livestock_annuity: bool = False
    forced_candidate_name: str | None = None


DEFAULT_OPTIMIZATION = OptimizationConfig()


def optimization_decision(
    obs: dict[str, Any], *, config: OptimizationConfig = DEFAULT_OPTIMIZATION,
):
    """Return action plus selected and scored alternatives.

    ``config.conservative_last_day`` is an experimental selector control. ``None``
    preserves the promoted behavior; ``-1`` excludes the conservative plan on
    every day; ``0`` permits it only on day 0. It changes candidate availability
    only, never the controller or action validator.  A positive
    ``config.commitment_days`` enables the experimental long-horizon plan contract;
    the default preserves the promoted daily selector exactly.
    """
    state = AgentState.from_observation(obs)
    memory = memory_for_player(state.player)
    memory.observe(obs)
    opponent_crops = (
        memory.opponent_snapshot.crops if memory.opponent_snapshot else {}
    )
    allow_capital_conservative = (
        config.conservative_last_day is None
        or state.day <= config.conservative_last_day
    )
    plans = generate_candidate_plans(
        state,
        opponent_crops=opponent_crops,
        allow_capital_conservative=allow_capital_conservative,
        allow_v16_bootstrap=config.allow_v16_bootstrap,
        v16_bootstrap_variant=config.v16_bootstrap_variant,
        allow_livestock_annuity=config.allow_livestock_annuity,
    )
    by_name = {plan.name: plan for plan in plans}
    if memory.strategic_plan_day != state.day:
        if config.commitment_days > 0 or config.minimum_switch_improvement > 0:
            selected, commitment, _ = choose_committed_plan(
                day=state.day,
                ranked_plans=plans,
                active=memory.strategic_commitment,
                commitment_days=config.commitment_days,
                minimum_improvement=config.minimum_switch_improvement,
            )
            memory.strategic_commitment = commitment
            memory.daily_task_budget = compile_daily_task_budget(
                state, selected.policy
            ).by_kind
        elif config.forced_candidate_name is not None:
            selected = by_name.get(config.forced_candidate_name)
            if selected is None:
                raise ValueError(
                    "forced candidate is not enabled: "
                    f"{config.forced_candidate_name}"
                )
        else:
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
    selected_policy = (
        maintain_existing_crop_coverage(selected.policy, state)
        if config.maintain_existing_crops else selected.policy
    )
    selected_policy = adjust_harvest_ages(
        selected_policy, config.harvest_age_offset,
    )
    execution_policy = replace(
        selected_policy,
        global_task_scheduling=True,
        persistent_task_bonus=40.0,
        execution=config.execution,
    )
    action = act_with_policy(obs, state, execution_policy)
    memory.record_submission(action)
    return action, selected, plans, state


def optimization_agent(
    obs: dict[str, Any], *, config: OptimizationConfig = DEFAULT_OPTIMIZATION,
) -> dict[str, list[Any]]:
    action, _, _, _ = optimization_decision(
        obs,
        config=config,
    )
    return action
