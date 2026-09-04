"""Persistent value/deadline tasks and global unit-task matching."""

from dataclasses import dataclass, field
from typing import Any

from .action_chains import chain_priority_multiplier
from .board import (
    animal_positions, crop_positions, empty_positions, manhattan_distance,
    nearest, shed_access_positions, structure_positions, weed_positions,
)
from .economy_model import MARKET_PARAMS, projected_crop_profit
from .models import Action, FarmPolicy, Position, Tile, animal_plans
from .routing import next_route_action


# Kaggriculture has 30 days of 24 simultaneous turns.  A task deadline may
# never extend beyond this final actionable step: work scheduled for a
# hypothetical "tomorrow" on day 29 is work that can never happen.
SEASON_LAST_STEP = 30 * 24 - 1

TASK_CHAIN_STEP = {
    "PLANT": ("CROP_CYCLE", 1), "WATER": ("CROP_CYCLE", 2),
    "HARVEST": ("CROP_CYCLE", 3), "BUILD_STRUCTURE": ("LIVESTOCK_SETUP", 0),
    "PICKUP_ANIMAL": ("LIVESTOCK_SETUP", 2), "PLACE_ANIMAL": ("LIVESTOCK_SETUP", 4),
    "PICKUP_FEED": ("LIVESTOCK_DAILY", 0), "FEED": ("LIVESTOCK_DAILY", 1),
    "CARE": ("LIVESTOCK_DAILY", 2), "ANIMAL_HARVEST": ("LIVESTOCK_DAILY", 3),
    "COLLECT_FERTILIZER": ("LIVESTOCK_DAILY", 4),
    "PICKUP_FERTILIZER": ("FERTILIZER_CYCLE", 0), "FERTILIZE": ("FERTILIZER_CYCLE", 2),
    "DIG": ("CAPACITY_RECOVERY", 1), "DELIVER_TO_SHED": ("MARKET_RECOVERY", 1),
}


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
    # Delivery, placement and pickup tasks often only make sense for the unit
    # already carrying the item.  Encoding that fact in the queue prevents a
    # different worker from being sent to a task it cannot execute.
    allowed_units: tuple[int, ...] | None = None
    # V4 semantic chain metadata. Empty values preserve all V3 behaviour.
    chain_id: str = ""
    chain_step: int = 0
    predecessor_effect: str = ""
    reserved_resource: str = ""
    completion_predicate: str = "task_disappears"
    failure_predicate: str = "deadline_expired"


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
        positions: list[Position] | None = None,
        inventories: list[dict[str, int]] | None = None,
        shed: dict[str, int] | None = None,
        batch_limits: dict[str, int] | None = None,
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
            positions=positions or (),
            inventories=inventories or (),
            shed=shed or {},
            batch_limits=batch_limits or {},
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
        reservation_retention_bonus: float = 0.0,
        day_end_feasibility_margin: int = 0,
        chain_commitment_hours: int = 0,
        task_priority_multipliers: dict[str, float] | None = None,
        unit_task_multipliers: dict[int, dict[str, float]] | None = None,
        allowed_task_kinds: set[str] | None = None,
        chain_priority_multipliers: dict[str, float] | None = None,
        unit_chain_preferences: dict[int, str] | None = None,
        interrupt_margin: float = 0.0,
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
                if allowed_task_kinds is not None and task.kind not in allowed_task_kinds:
                    continue
                if task.allowed_units is not None and unit not in task.allowed_units:
                    continue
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
                reservation_retention = (
                    reservation_retention_bonus
                    if previous == task.task_id else 0.0
                )
                switching = task_switch_penalty if previous is not None and previous != task.task_id else 0.0
                started = self.assignment_started_steps.get(unit, current_step)
                committed = (
                    previous == task.task_id
                    and current_step - started < max(0, chain_commitment_hours)
                )
                commitment = 10000.0 if committed else 0.0
                chain_multiplier = 1.0
                if task_priority_multipliers is not None:
                    chain_multiplier = float(task_priority_multipliers.get(task.kind, 1.0))
                elif value_gated_chains:
                    chain_multiplier = chain_priority_multiplier(task.kind)
                role_multiplier = float((unit_task_multipliers or {}).get(unit, {}).get(task.kind, 1.0))
                semantic_chain_multiplier = float((chain_priority_multipliers or {}).get(task.chain_id, 1.0))
                preferred_chain = (unit_chain_preferences or {}).get(unit)
                chain_continuity = (
                    max(0.0, float(interrupt_margin))
                    if preferred_chain and preferred_chain == task.chain_id else 0.0
                )
                utility = (
                    chain_multiplier * semantic_chain_multiplier * role_multiplier * task.value
                    + deadline_weight * urgency
                    + continuity
                    + reservation_retention
                    + commitment
                    + chain_continuity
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
    allowed_units: tuple[int, ...] | None = None,
    task_suffix: str = "",
    chain_id: str = "",
    chain_step: int = 0,
    predecessor_effect: str = "",
    reserved_resource: str = "",
    completion_predicate: str = "task_disappears",
    failure_predicate: str = "deadline_expired",
) -> Task:
    if not chain_id:
        chain_id, chain_step = TASK_CHAIN_STEP.get(kind, ("", 0))
    suffix = f":{crop}" if crop else ""
    suffix += f":{task_suffix}" if task_suffix else ""
    return Task(
        task_id=f"{kind}:{target[0]}:{target[1]}{suffix}",
        kind=kind,
        target=target,
        deadline_step=deadline,
        value=float(value),
        action=action,
        crop=crop,
        required_item=required_item,
        allowed_units=allowed_units,
        chain_id=chain_id,
        chain_step=chain_step,
        predecessor_effect=predecessor_effect,
        reserved_resource=reserved_resource,
        completion_predicate=completion_predicate,
        failure_predicate=failure_predicate,
    )


def generate_tasks(
    *,
    tiles: list[list[Tile]],
    seeds: dict[str, int],
    day: int,
    hour: int,
    policy: FarmPolicy,
    prices: dict[str, int],
    positions: tuple[Position, ...] | list[Position] = (),
    inventories: tuple[dict[str, int], ...] | list[dict[str, int]] = (),
    shed: dict[str, int] | None = None,
    batch_limits: dict[str, int] | None = None,
) -> list[Task]:
    tasks: list[Task] = []
    end_of_day = day * 24 + 23
    stored = shed or {}
    limits = batch_limits or {}
    crop_plans = {plan.crop: plan for plan in policy.crops}

    # V3.1 logistics chain: every carrying unit receives an explicit return
    # task.  Unlike the old eligibility trick, DELIVER_TO_SHED participates in
    # the same value/deadline/role matching as every productive task.
    shed_slots = shed_access_positions(len(tiles)) if tiles else []
    for unit, inventory in enumerate(inventories):
        carried_units = sum(max(0, int(quantity)) for quantity in inventory.values())
        carried_value = sum(
            max(0, int(quantity)) * int(prices.get(product, MARKET_PARAMS.get(product, (0,))[0]))
            for product, quantity in inventory.items()
        )
        transport_batch = max(1, int(limits.get("transport_batch_size", 1)))
        if carried_value <= 0 or not shed_slots or (carried_units < transport_batch and hour < 22):
            continue
        position = positions[unit] if unit < len(positions) else shed_slots[unit % len(shed_slots)]
        target = min(shed_slots, key=lambda slot: manhattan_distance(position, slot))
        tasks.append(_task(
            "DELIVER_TO_SHED", target,
            deadline=end_of_day,
            value=max(80.0, float(carried_value)),
            action=("DROP",),
            allowed_units=(unit,),
            task_suffix=f"unit{unit}",
        ))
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

    # V3.1 construction and animal-placement chain.  These used to exist only
    # in fallback planning, so a busy global queue could indefinitely defer
    # the capital expenditure required by an otherwise valid macro strategy.
    available_empty = empty_positions(tiles)
    planned_structure_targets: set[Position] = set()
    for plan in plans_by_animal.values():
        structures = structure_positions(tiles, plan.structure)
        missing = max(0, plan.target_count - len(structures))
        for target in available_empty:
            if missing <= 0:
                break
            if target in planned_structure_targets:
                continue
            planned_structure_targets.add(target)
            missing -= 1
            tasks.append(_task(
                "BUILD_STRUCTURE", target,
                deadline=min(SEASON_LAST_STEP, plan.last_purchase_day * 24 + 23),
                value=220.0,
                action=(f"BUILD_{plan.structure}",),
                crop=plan.structure,
            ))

    for unit, inventory in enumerate(inventories):
        position = positions[unit] if unit < len(positions) else (0, 0)
        for animal, plan in plans_by_animal.items():
            if int(inventory.get(animal, 0)) <= 0:
                continue
            targets = structure_positions(tiles, plan.structure, occupied=False)
            target = nearest(position, targets)
            if target is not None:
                tasks.append(_task(
                    "PLACE_ANIMAL", target,
                    deadline=min(SEASON_LAST_STEP, plan.last_purchase_day * 24 + 23),
                    value=260.0,
                    action=("PLACE", animal),
                    crop=animal,
                    allowed_units=(unit,),
                ))

    if shed_slots:
        pickup_target = shed_slots[0]
        for animal, plan in plans_by_animal.items():
            unplaced = max(0, plan.target_count - len(animal_positions(tiles, animal)))
            has_space = bool(structure_positions(tiles, plan.structure, occupied=False))
            if unplaced > 0 and has_space and int(stored.get(animal, 0)) > 0:
                tasks.append(_task(
                    "PICKUP_ANIMAL", pickup_target,
                    deadline=min(SEASON_LAST_STEP, plan.last_purchase_day * 24 + 23),
                    value=240.0,
                    action=("PICKUP", animal),
                    crop=animal,
                ))
        hungry_count = sum(
            1 for row in tiles for tile in row
            if isinstance(tile, dict) and "animal" in tile and not tile.get("fed_today", False)
        )
        if hungry_count and int(stored.get("WHEAT", 0)) > 0:
            tasks.append(_task(
                "PICKUP_FEED", pickup_target,
                deadline=end_of_day,
                value=180.0,
                action=("PICKUP", "WHEAT", min(
                    hungry_count, int(stored["WHEAT"]),
                    max(1, int(limits.get("feed_batch_size", hungry_count))),
                    max(1, int(limits.get("pickup_batch_size", hungry_count))),
                )),
                crop="WHEAT",
            ))
        if policy.fertilizer.enabled and int(stored.get("FERTILIZER", 0)) > 0:
            tasks.append(_task(
                "PICKUP_FERTILIZER", pickup_target,
                deadline=end_of_day,
                value=120.0,
                action=("PICKUP", "FERTILIZER", min(
                    int(stored.get("FERTILIZER", 0)),
                    max(1, int(limits.get("fertilizer_batch_size", 1))),
                )),
                crop="FERTILIZER",
            ))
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
