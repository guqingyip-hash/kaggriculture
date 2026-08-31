"""Persistent value/deadline tasks and global unit-task matching."""

from dataclasses import dataclass, field
from typing import Any

from .action_chains import chain_priority_multiplier
from .board import crop_positions, empty_positions, manhattan_distance, weed_positions
from .economy_model import MARKET_PARAMS, projected_crop_profit
from .models import Action, FarmPolicy, Position, Tile, animal_plans
from .routing import next_route_action


# Kaggriculture has 30 days of 24 simultaneous turns.  A task deadline may
# never extend beyond this final actionable step: work scheduled for a
# hypothetical "tomorrow" on day 29 is work that can never happen.
SEASON_LAST_STEP = 30 * 24 - 1


@dataclass(frozen=True)
class Task:
    task_id: str
    kind: str
    target: Position
    deadline_step: int
    value: float
    action: tuple[Any, ...]
    crop: str | None = None
    # Some actions are only executable by a worker already carrying an item.
    # Keeping this on the task lets global matching avoid assigning FEED to a
    # worker that would arrive empty-handed.
    required_item: str | None = None


@dataclass
class PersistentTaskQueue:
    """Tasks survive across hours while their state predicate remains true."""

    tasks: dict[str, Task] = field(default_factory=dict)
    assignments: dict[int, str] = field(default_factory=dict)
    assignment_started_steps: dict[int, int] = field(default_factory=dict)
    day: int = -1

    def clear(self) -> None:
        self.tasks.clear()
        self.assignments.clear()
        self.assignment_started_steps.clear()
        self.day = -1

    def refresh(
        self,
        *,
        tiles: list[list[Tile]],
        seeds: dict[str, int],
        day: int,
        hour: int,
        policy: FarmPolicy,
        prices: dict[str, int] | None = None,
    ) -> None:
        if day != self.day:
            self.assignments.clear()
            self.assignment_started_steps.clear()
            self.day = day
        updated = generate_tasks(
            tiles=tiles,
            seeds=seeds,
            day=day,
            hour=hour,
            policy=policy,
            prices=prices or {},
        )
        self.tasks = {task.task_id: task for task in updated}
        self.assignments = {
            unit: task_id
            for unit, task_id in self.assignments.items()
            if task_id in self.tasks
        }
        self.assignment_started_steps = {
            unit: step for unit, step in self.assignment_started_steps.items()
            if unit in self.assignments
        }

    def assign(
        self,
        *,
        positions: list[Position],
        current_step: int,
        persistent_bonus: float,
        eligible_units: set[int] | None = None,
        require_feasible: bool = False,
        inventories: list[dict[str, int]] | None = None,
        value_gated_chains: bool = False,
        deadline_weight: float = 1.0,
        travel_cost_weight: float = 4.0,
        task_switch_penalty: float = 0.0,
        day_end_feasibility_margin: int = 0,
        chain_commitment_hours: int = 0,
    ) -> dict[int, Task]:
        """Globally greedily match the best unit-task edges.

        All unit-task utilities are compared in one list, so a valuable urgent
        task can claim its closest unit instead of being hidden by unit order.
        """
        edges: list[tuple[float, int, str]] = []
        for unit, position in enumerate(positions):
            if eligible_units is not None and unit not in eligible_units:
                continue
            previous = self.assignments.get(unit)
            for task in self.tasks.values():
                if task.required_item is not None:
                    inventory = inventories[unit] if inventories and unit < len(inventories) else {}
                    if int(inventory.get(task.required_item, 0)) <= 0:
                        continue
                distance = manhattan_distance(position, task.target)
                # Keep legacy urgency unchanged. The inclusive slot count is
                # only used by the V2 feasibility check: the deadline step
                # itself is still actionable.
                remaining = max(0, task.deadline_step - current_step)
                remaining_slots = remaining + 1
                # A direct action still costs one turn after arrival. Do not
                # assign a route that cannot reach and execute by the deadline.
                required_slots = distance + 1 + max(0, day_end_feasibility_margin)
                if require_feasible and required_slots > remaining_slots:
                    continue
                # Positions reset at day end, so a walk that cannot reach and
                # execute before midnight is erased even when the task itself
                # survives until tomorrow. Never start such a route.
                hours_left_today = 24 - (current_step % 24)
                if require_feasible and required_slots > hours_left_today:
                    continue
                urgency = 240.0 / (remaining + 1)
                continuity = persistent_bonus if previous == task.task_id else 0.0
                switching = task_switch_penalty if previous is not None and previous != task.task_id else 0.0
                started = self.assignment_started_steps.get(unit, current_step)
                committed = (
                    previous == task.task_id
                    and current_step - started < max(0, chain_commitment_hours)
                )
                commitment = 10000.0 if committed else 0.0
                chain_multiplier = 1.0
                if value_gated_chains:
                    chain_multiplier = chain_priority_multiplier(task.kind)
                utility = (
                    chain_multiplier * task.value
                    + deadline_weight * urgency
                    + continuity
                    + commitment
                    - switching
                    - travel_cost_weight * distance
                )
                edges.append((utility, unit, task.task_id))
        edges.sort(reverse=True)

        selected: dict[int, Task] = {}
        used_tasks: set[str] = set()
        used_targets: set[Position] = set()
        for utility, unit, task_id in edges:
            task = self.tasks[task_id]
            if utility <= 0:
                continue
            if unit in selected or task_id in used_tasks or task.target in used_targets:
                continue
            selected[unit] = task
            used_tasks.add(task_id)
            used_targets.add(task.target)
        previous_assignments = self.assignments
        previous_starts = self.assignment_started_steps
        self.assignments = {
            unit: task.task_id for unit, task in selected.items()
        }
        self.assignment_started_steps = {
            unit: (
                previous_starts.get(unit, current_step)
                if previous_assignments.get(unit) == task.task_id
                else current_step
            )
            for unit, task in selected.items()
        }
        return selected

    @staticmethod
    def action_for(
        task: Task, *, position: Position, tiles: list[list[Tile]]
    ) -> Action:
        if position == task.target:
            return list(task.action)
        return next_route_action(tiles, position, task.target)


def _task(
    kind: str,
    target: Position,
    *,
    deadline: int,
    value: float,
    action: tuple[Any, ...],
    crop: str | None = None,
    required_item: str | None = None,
) -> Task:
    suffix = f":{crop}" if crop else ""
    return Task(
        task_id=f"{kind}:{target[0]}:{target[1]}{suffix}",
        kind=kind,
        target=target,
        deadline_step=deadline,
        value=float(value),
        action=action,
        crop=crop,
        required_item=required_item,
    )


def generate_tasks(
    *,
    tiles: list[list[Tile]],
    seeds: dict[str, int],
    day: int,
    hour: int,
    policy: FarmPolicy,
    prices: dict[str, int],
) -> list[Task]:
    tasks: list[Task] = []
    end_of_day = day * 24 + 23
    crop_plans = {plan.crop: plan for plan in policy.crops}
    for y, row in enumerate(tiles):
        for x, tile in enumerate(row):
            if not isinstance(tile, dict):
                continue
            position = (x, y)
            if tile.get("kind") == "PLANT":
                crop = str(tile.get("crop"))
                plan = crop_plans.get(crop)
                if plan is None:
                    continue
                price = int(prices.get(crop, MARKET_PARAMS[crop][0]))
                if not tile.get("watered_today", False):
                    tasks.append(_task(
                        "WATER",
                        position,
                        deadline=end_of_day,
                        value=max(100.0, price * max(1, int(tile.get("yield_units", 1)))),
                        action=("WATER",),
                        crop=crop,
                    ))
                    continue
                age = day - int(tile.get("planted_day", day))
                units = int(tile.get("yield_units", 0))
                if age >= plan.harvest_age_days and units > 0:
                    tasks.append(_task(
                        "HARVEST",
                        position,
                        # A normal harvest can wait until the following day,
                        # but the final-day harvest must be completed before
                        # the season closes.  The old deadline (743 on day
                        # 29) understated urgency for crops that were about
                        # to become worthless at step 719.
                        deadline=min(SEASON_LAST_STEP, end_of_day + 24),
                        value=price * units,
                        action=("HARVEST",),
                        crop=crop,
                    ))

    # Animal work is part of the same global queue as crop work.  Previously
    # it only existed in local fallback logic, so a distant worker could claim
    # a low-value crop task while a worker carrying WHEAT was not directed to
    # a hungry animal.  A required-item constraint makes FEED executable.
    plans_by_animal = {
        plan.animal: plan for plan in animal_plans(policy)
        if plan.target_count > 0
    }
    product_for_animal = {"GOOSE": "EGG", "COW": "MILK", "SHEEP": "WOOL"}
    for y, row in enumerate(tiles):
        for x, tile in enumerate(row):
            if not isinstance(tile, dict) or "animal" not in tile:
                continue
            animal = str(tile.get("animal"))
            plan = plans_by_animal.get(animal)
            if plan is None:
                continue
            position = (x, y)
            product = product_for_animal.get(animal, "EGG")
            price = int(prices.get(product, MARKET_PARAMS[product][0]))
            if int(tile.get("yield_units", 0)) > 0:
                tasks.append(_task(
                    "ANIMAL_HARVEST", position,
                    deadline=min(SEASON_LAST_STEP, end_of_day + 24),
                    value=max(120.0, price * int(tile.get("yield_units", 1))),
                    action=("HARVEST",),
                ))
            if plan.collect_fertilizer and tile.get("fertilizer_available", False):
                tasks.append(_task(
                    "COLLECT_FERTILIZER", position,
                    deadline=end_of_day + 24,
                    value=100.0,
                    action=("COLLECT_FERTILIZER",),
                ))
            if (plan.care and tile.get("fed_today", False)
                    and not tile.get("cared_today", False)):
                tasks.append(_task(
                    "CARE", position,
                    deadline=end_of_day,
                    value=max(110.0, price * 0.75),
                    action=("CARE",),
                ))
            if not tile.get("fed_today", False):
                tasks.append(_task(
                    "FEED", position,
                    deadline=end_of_day,
                    value=max(140.0, price),
                    action=("FEED",),
                    required_item="WHEAT",
                ))

    for position in weed_positions(tiles):
        tasks.append(_task(
            "DIG",
            position,
            deadline=end_of_day + 48,
            value=18.0,
            action=("DIG",),
        ))

    available = empty_positions(tiles)
    used_positions: set[Position] = set()
    for plan in policy.crops:
        if day > plan.last_planting_day:
            continue
        active = len(crop_positions(tiles, plan.crop))
        count = min(
            max(0, plan.target_plots - active),
            max(0, int(seeds.get(plan.crop, 0))),
        )
        price = int(prices.get(plan.crop, MARKET_PARAMS[plan.crop][0]))
        margin = projected_crop_profit(
            plan,
            current_price=price,
            remaining_days=max(0, 30 - day),
        )
        selected = [
            position for position in available if position not in used_positions
        ][:count]
        for position in selected:
            used_positions.add(position)
            tasks.append(_task(
                "PLANT",
                position,
                deadline=end_of_day,
                value=max(30.0, margin),
                action=("PLANT", plan.crop),
                crop=plan.crop,
            ))
    return tasks
