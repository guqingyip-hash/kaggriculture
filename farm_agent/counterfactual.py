"""Counterfactual candidate rollouts via environment restore.

Gate 1 established that kaggriculture is stateless: restoring an env from
`steps[:k+1]` plus `info={"seed": seed}` reproduces the continuation
bit-for-bit under matched actions. This module uses that capability to answer
the question the observational dataset cannot: what would each *unselected*
candidate plan have returned from this exact decision point?

Caveats recorded from the Gate 1 audit:

- `env.clone()` drops the seed; never use it. Restore through `make` instead.
- Weed draws scale with empty-tile count, so branches that change board
  occupancy may desync later weed/shop draws (CRN noise source).
- Opponent agents with unseeded internal randomness (e.g. the built-in
  "random" agent) produce different actions in each branch. Counterfactual
  labels are only matched-randomness-exact for deterministic opponents.
"""

import copy
import json
from dataclasses import replace
from typing import Any, Callable

from kaggle_environments import make

from .controller import act_with_policy
from .memory import EpisodeMemory, memory_for_player
from .models import FarmPolicy
from .optimization import optimization_agent
from .state import AgentState
from .strategy import CandidatePlan
from .validation import validate_submission

ENVIRONMENT_NAME = "kaggriculture"


def pure_steps(env: Any, count: int) -> list[Any]:
    """Snapshot the first `count` steps as plain JSON data (no Struct refs)."""
    return json.loads(json.dumps(env.steps[:count]))


def restore_env(
    steps: list[Any], seed: Any, configuration: dict[str, Any]
) -> Any:
    """Rebuild an env at the end of `steps` with matched daily randomness."""
    config = dict(configuration)
    config.pop("seed", None)  # the seed lives in info after scrubbing
    return make(
        ENVIRONMENT_NAME,
        configuration=config,
        info={"seed": seed},
        steps=steps,
    )


def snapshot_memory(player: int) -> EpisodeMemory:
    """Deep-copy the player's episode memory for later restoration."""
    return copy.deepcopy(memory_for_player(player))


def restore_memory(player: int, snapshot: EpisodeMemory) -> None:
    """Overwrite the player's live memory with a previously taken snapshot."""
    target = memory_for_player(player)
    fresh = copy.deepcopy(snapshot)
    target.__dict__.clear()
    target.__dict__.update(fresh.__dict__)


def forced_plan_agent(policy: FarmPolicy) -> Callable[[dict], dict]:
    """Agent that executes one fixed plan with the production execution
    overrides, mirroring optimization_decision's execution path."""

    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        state = AgentState.from_observation(obs)
        memory = memory_for_player(state.player)
        memory.observe(obs)
        execution_policy = replace(
            policy,
            global_task_scheduling=True,
            persistent_task_bonus=40.0,
        )
        action = act_with_policy(obs, state, execution_policy)
        memory.record_submission(action)
        return action

    return agent


def intervention_plan_agent(
    policy: FarmPolicy, *, intervention_until_step: int
) -> Callable[[dict], dict]:
    """Use ``policy`` briefly, then resume the promoted daily selector.

    This is intentionally different from a commit-to-terminal rollout.  It
    labels the causal question the live agent actually faces: what happens if
    we use this candidate *now*, but retain the ability to replan tomorrow?
    """
    forced = forced_plan_agent(policy)

    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        step = int(obs.get("step", int(obs.get("day", 0)) * 24
                                  + int(obs.get("hour", 0))))
        if step < intervention_until_step:
            return forced(obs)
        return optimization_agent(obs)

    return agent


def apply_market_intervention(
    action: dict[str, list[Any]],
    obs: dict[str, Any],
    *,
    crop: str,
    mode: str,
) -> dict[str, list[Any]]:
    """Apply one legal, explicit market-order intervention to an action.

    ``sell_all`` and ``hold`` operate on the current farm's shed only.  They
    deliberately do not invent product that a worker is still carrying, and
    they preserve all non-target market orders chosen by the production agent.
    The function is pure so causal-experiment scripts can test it without an
    environment rollout.
    """
    if mode not in {"sell_all", "hold"}:
        raise ValueError(f"unsupported market intervention: {mode}")
    player = int(obs["player"])
    shed = (obs.get("private", {}) or {}).get("shed", {}) or {}
    amount = max(0, int(shed.get(crop, 0)))
    market = [
        list(order)
        for order in (action.get("market", []) or [])
        if not (
            isinstance(order, list)
            and len(order) >= 2
            and order[0] == "SELL"
            and order[1] == crop
        )
    ]
    if mode == "sell_all" and amount > 0:
        market.append(["SELL", crop, amount])
    proposed = {
        "farmer": list(action.get("farmer", ["PASS"])),
        "hands": [list(hand) for hand in (action.get("hands", []) or [])],
        "market": market,
    }
    farm = obs["farms"][player]
    return validate_submission(
        proposed,
        positions=[
            tuple(farm.get("farmer", (0, 0))),
            *[tuple(hand) for hand in farm.get("hands", [])],
        ],
        tiles=farm.get("tiles", []),
    )


def own_market_intervention_agent(
    *, crop: str, mode: str, intervention_day: int
) -> Callable[[dict], dict]:
    """Run production control, overriding one crop's sales for one day only."""

    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        action = optimization_agent(obs)
        if int(obs.get("day", 0)) != intervention_day:
            return action
        return apply_market_intervention(action, obs, crop=crop, mode=mode)

    return agent


def rollout_own_market_intervention(
    *,
    steps: list[Any],
    seed: Any,
    configuration: dict[str, Any],
    opponent: str,
    seat: int,
    player: int,
    memory_snapshot: EpisodeMemory,
    crop: str,
    mode: str,
    intervention_day: int,
) -> dict[str, Any]:
    """Restore and measure a one-day own-sale causal intervention."""
    restore_memory(player, memory_snapshot)
    env = restore_env(steps, seed, configuration)
    own_agent = own_market_intervention_agent(
        crop=crop, mode=mode, intervention_day=intervention_day
    )
    agents = [own_agent, opponent] if seat == 0 else [opponent, own_agent]
    env.run(agents)
    final = env.steps[-1]
    own_score = float(final[seat].reward or 0.0)
    opponent_score = float(final[1 - seat].reward or 0.0)
    return {
        "counterfactual_final_score": own_score,
        "counterfactual_opponent_score": opponent_score,
        "counterfactual_score_difference": own_score - opponent_score,
        "branch_steps": len(env.steps),
        "intervention": {
            "kind": "own_market_sale",
            "crop": crop,
            "mode": mode,
            "day": intervention_day,
        },
    }


def rollout_candidate(
    *,
    steps: list[Any],
    seed: Any,
    configuration: dict[str, Any],
    policy: FarmPolicy,
    opponent: str,
    seat: int,
    player: int,
    memory_snapshot: EpisodeMemory,
    intervention_steps: int | None = None,
) -> dict[str, Any]:
    """Restore a decision point and roll one candidate plan.

    With ``intervention_steps=None`` the candidate is committed to terminal.
    Otherwise it controls only that many environment steps and the promoted
    daily selector resumes afterwards.  Returns terminal outcomes.
    """
    restore_memory(player, memory_snapshot)
    env = restore_env(steps, seed, configuration)
    if intervention_steps is None:
        own_agent = forced_plan_agent(policy)
    else:
        start_step = len(steps) - 1
        own_agent = intervention_plan_agent(
            policy,
            intervention_until_step=start_step + intervention_steps,
        )
    agents = [own_agent, opponent]
    if seat == 1:
        agents = [opponent, own_agent]
    env.run(agents)
    final = env.steps[-1]
    own_score = float(final[seat].reward or 0.0)
    opponent_score = float(final[1 - seat].reward or 0.0)
    return {
        "counterfactual_final_score": own_score,
        "counterfactual_opponent_score": opponent_score,
        "counterfactual_score_difference": own_score - opponent_score,
        "counterfactual_outcome": (
            "win" if own_score > opponent_score
            else "loss" if own_score < opponent_score
            else "tie"
        ),
        "branch_steps": len(env.steps),
    }


def counterfactual_labels(
    *,
    plans: list[CandidatePlan],
    steps: list[Any],
    seed: Any,
    configuration: dict[str, Any],
    opponent: str,
    seat: int,
    player: int,
    memory_snapshot: EpisodeMemory,
    intervention_steps: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Roll every candidate plan from one decision point under one seed."""
    labels = {}
    for plan in plans:
        labels[plan.name] = rollout_candidate(
            steps=steps,
            seed=seed,
            configuration=configuration,
            policy=plan.policy,
            opponent=opponent,
            seat=seat,
            player=player,
            memory_snapshot=memory_snapshot,
            intervention_steps=intervention_steps,
        )
    return labels
