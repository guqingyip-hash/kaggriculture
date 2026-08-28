"""Policy-aware explanations for a unit that returned ``PASS``.

The legacy PASS audit asks only whether a board contains visible work.  This
module reconstructs the current-turn task graph for a supplied policy and
separates policy exclusion, missing resources, global ownership, and a
potential allocator gap.  It is diagnostic only; it never changes an action.
"""

from dataclasses import dataclass
from typing import Any

from .board import manhattan_distance
from .models import FarmPolicy, Position
from .pass_audit import visible_work_positions
from .state import AgentState
from .tasks import PersistentTaskQueue, Task, generate_tasks


@dataclass(frozen=True)
class PolicyPassAssessment:
    category: str
    visible_work_count: int
    policy_task_count: int
    feasible_policy_task_count: int
    nearest_policy_task_distance: int | None
    assigned_task_kind: str | None = None
    visible_work_kinds: tuple[str, ...] = ()


def _visible_work_kinds(obs: dict[str, Any], player: int) -> tuple[str, ...]:
    """Name visible work predicates so exclusion is not one opaque bucket."""
    farms = obs.get("farms", [])
    farm = farms[player] if player < len(farms) else {}
    kinds: set[str] = set()
    for row in farm.get("tiles", []) or []:
        for tile in row:
            if not isinstance(tile, dict):
                continue
            if tile.get("kind") == "WEED":
                kinds.add("DIG")
            elif tile.get("kind") == "PLANT":
                crop = str(tile.get("crop", "UNKNOWN"))
                if not tile.get("watered_today", True):
                    kinds.add(f"WATER:{crop}")
                if int(tile.get("yield_units", 0) or 0) > 0:
                    kinds.add(f"HARVEST:{crop}")
            elif "animal" in tile:
                animal = str(tile.get("animal", "UNKNOWN"))
                if not tile.get("fed_today", True):
                    kinds.add(f"FEED:{animal}")
                if int(tile.get("yield_units", 0) or 0) > 0:
                    kinds.add(f"ANIMAL_HARVEST:{animal}")
    return tuple(sorted(kinds))


def _has_only_deferred_harvest(
    state: AgentState, policy: FarmPolicy,
) -> bool:
    """Tell visible yield from a genuinely due harvest.

    A positive ``yield_units`` is an available partial crop yield, not an
    unconditional instruction to harvest.  The policy may deliberately wait
    until its harvest-age threshold.  The legacy visibility audit conflated
    that planned wait with excluded work.
    """
    plans = {plan.crop: plan for plan in policy.crops}
    saw_deferred, saw_other_visible_work = False, False
    for row in state.tiles:
        for tile in row:
            if not isinstance(tile, dict):
                continue
            if tile.get("kind") == "WEED":
                saw_other_visible_work = True
                continue
            if tile.get("kind") != "PLANT":
                continue
            crop = str(tile.get("crop", "UNKNOWN"))
            if not tile.get("watered_today", True):
                saw_other_visible_work = True
            if int(tile.get("yield_units", 0) or 0) <= 0:
                continue
            plan = plans.get(crop)
            age = state.day - int(tile.get("planted_day", state.day))
            if plan is not None and age < plan.harvest_age_days:
                saw_deferred = True
            else:
                saw_other_visible_work = True
    return saw_deferred and not saw_other_visible_work


def _can_finish_today(position: Position, task: Task, hour: int) -> bool:
    """A route needs distance moves followed by one direct work action."""
    return manhattan_distance(position, task.target) + 1 <= 24 - hour


def assess_policy_pass(
    obs: dict[str, Any], *, policy: FarmPolicy, unit: int,
    position: Position, inventory: dict[str, int],
) -> PolicyPassAssessment:
    """Classify one PASS using generated tasks and a fresh global matching.

    This is a reconstruction, not a claim that a replay's persistent queue
    made the same assignment.  The category names preserve that distinction.
    """
    visible = visible_work_positions(obs, int(obs.get("player", 0)))
    visible_kinds = _visible_work_kinds(obs, int(obs.get("player", 0)))
    if any(int(amount) > 0 for amount in inventory.values()):
        return PolicyPassAssessment("transport_pending", len(visible), 0, 0, None, visible_work_kinds=visible_kinds)

    state = AgentState.from_observation(obs)
    tasks = generate_tasks(
        tiles=state.tiles, seeds=state.seeds, day=state.day, hour=state.hour,
        policy=policy, prices=state.market_prices,
    )
    executable, blocked_inputs = [], 0
    for task in tasks:
        if task.required_item and int(inventory.get(task.required_item, 0)) <= 0:
            blocked_inputs += 1
            continue
        executable.append(task)
    feasible = [task for task in executable if _can_finish_today(position, task, state.hour)]
    nearest = (min(manhattan_distance(position, task.target) for task in executable)
               if executable else None)
    if not tasks:
        if visible:
            category = (
                "deferred_harvest_by_policy"
                if _has_only_deferred_harvest(state, policy)
                else "policy_excluded_visible_work"
            )
        else:
            category = "no_policy_task"
        return PolicyPassAssessment(category, len(visible), 0, 0, None, visible_work_kinds=visible_kinds)
    if not executable:
        return PolicyPassAssessment("resource_blocked", len(visible), len(tasks), 0, None, visible_work_kinds=visible_kinds)
    if not feasible:
        return PolicyPassAssessment("day_end_unreachable", len(visible), len(tasks), 0, nearest, visible_work_kinds=visible_kinds)

    queue = PersistentTaskQueue()
    queue.refresh(
        tiles=state.tiles, seeds=state.seeds, day=state.day, hour=state.hour,
        policy=policy, prices=state.market_prices,
    )
    assignment = queue.assign(
        positions=state.positions, current_step=state.day * 24 + state.hour,
        persistent_bonus=policy.persistent_task_bonus,
        inventories=state.inventories, require_feasible=True,
        value_gated_chains=policy.execution.value_gated_chains,
    )
    assigned = assignment.get(unit)
    if assigned is not None:
        return PolicyPassAssessment(
            "reconstructed_allocator_gap", len(visible), len(tasks),
            len(feasible), nearest, assigned.kind, visible_kinds,
        )
    claimed_targets = {task.target for task in assignment.values()}
    if any(task.target in claimed_targets for task in feasible):
        return PolicyPassAssessment(
            "claimed_by_other_unit", len(visible), len(tasks), len(feasible), nearest,
            visible_work_kinds=visible_kinds,
        )
    return PolicyPassAssessment(
        "reconstructed_allocator_gap", len(visible), len(tasks), len(feasible), nearest,
        visible_work_kinds=visible_kinds,
    )
