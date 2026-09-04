"""Unit-task generation and scheduling.

Public economic helpers are re-exported for backward compatibility.
"""

from dataclasses import dataclass, field

from .board import (
    animal_positions,
    crop_positions,
    empty_positions,
    harvestable_positions,
    is_valid_position,
    nearest,
    plan_by_crop,
    positions_matching,
    shed_access_positions,
    structure_positions,
    unwatered_positions,
    weed_positions,
)
from .models import (
    Action,
    ExecutionOptions,
    FarmPolicy,
    Position,
    Tile,
    UnitPlan,
    animal_plans,
)
from .routing import next_route_action
from .quadrants import assign_worker_quadrants, prefer_quadrant
from .quadrants import QUADRANTS
from .economics import fibonacci_hire_cost, market_actions, should_hire
from .tasks import PersistentTaskQueue
from .execution_genome import worker_task_multipliers


def _route(tiles: list[list[Tile]], current: Position, target: Position) -> Action:
    return next_route_action(tiles, current, target)


@dataclass
class SchedulingLedger:
    """Mutable per-turn resource reservations shared by all unit planners."""

    seeds: dict[str, int]
    shed: dict[str, int]
    reserved_targets: set[Position] = field(default_factory=set)
    planned_plants: dict[str, int] = field(default_factory=dict)
    planned_builds: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_state(
        cls, seeds: dict[str, int], shed: dict[str, int] | None
    ) -> "SchedulingLedger":
        return cls(
            seeds={crop: int(count) for crop, count in seeds.items()},
            shed={item: int(count) for item, count in (shed or {}).items()},
        )

    def commit(self, plan: UnitPlan) -> None:
        if plan.target is not None:
            self.reserved_targets.add(plan.target)
        if plan.planted_crop is not None and plan.action[0] == "PLANT":
            crop = plan.planted_crop
            self.seeds[crop] = max(0, self.seeds.get(crop, 0) - 1)
            self.planned_plants[crop] = self.planned_plants.get(crop, 0) + 1
        if plan.action[0] == "PICKUP" and len(plan.action) > 1:
            item = str(plan.action[1])
            self.shed[item] = max(0, self.shed.get(item, 0) - 1)
        if plan.action[0].startswith("BUILD_"):
            structure = plan.action[0].removeprefix("BUILD_")
            self.planned_builds[structure] = self.planned_builds.get(structure, 0) + 1


def next_crop_to_plant(
    tiles: list[list[Tile]],
    seeds: dict[str, int],
    day: int,
    policy: FarmPolicy,
    planned_plants: dict[str, int] | None = None,
) -> str | None:
    planned = planned_plants if planned_plants is not None else {}
    for crop_plan in policy.crops:
        active = (
            len(crop_positions(tiles, crop_plan.crop))
            + planned.get(crop_plan.crop, 0)
        )
        if (
            day <= crop_plan.last_planting_day
            and active < crop_plan.target_plots
            and int(seeds.get(crop_plan.crop, 0)) > 0
        ):
            return crop_plan.crop
    return None


def _available(candidates: list[Position], reserved: set[Position]) -> list[Position]:
    return [position for position in candidates if position not in reserved]


def plan_unit_action(
    *,
    tiles: list[list[Tile]],
    position: Position,
    inventory: dict[str, int],
    seeds: dict[str, int],
    shed: dict[str, int] | None = None,
    day: int,
    policy: FarmPolicy,
    reserved_targets: set[Position] | None = None,
    planned_plants: dict[str, int] | None = None,
    planned_builds: dict[str, int] | None = None,
    preferred_quadrant: str | None = None,
) -> UnitPlan:
    reserved = reserved_targets if reserved_targets is not None else set()
    planned = planned_plants if planned_plants is not None else {}
    stored = shed if shed is not None else {}
    builds = planned_builds if planned_builds is not None else {}
    def choose(candidates: list[Position]) -> Position | None:
        return prefer_quadrant(
            position, candidates, len(tiles), preferred_quadrant
        )
    if not is_valid_position(tiles, position):
        return UnitPlan(["PASS"])

    current_tile = tiles[position[1]][position[0]]
    crop_plans = plan_by_crop(policy)

    herd_plans = animal_plans(policy)
    plans_by_animal = {plan.animal: plan for plan in herd_plans}
    carried_species = next(
        (
            animal for animal in plans_by_animal
            if int(inventory.get(animal, 0)) > 0
        ),
        None,
    )
    carried_plan = plans_by_animal.get(carried_species) if carried_species else None
    empty_structures = _available(
        structure_positions(
            tiles, carried_plan.structure if carried_plan else "", occupied=False
        ),
        reserved,
    )
    if carried_plan is not None and empty_structures:
        target = choose(empty_structures)
        action = (["PLACE", carried_plan.animal]
                  if position == target else _route(tiles, position, target))
        return UnitPlan(action, target)

    animals = _available(
        [
            p
            for plan in herd_plans if plan.target_count > 0
            for p in animal_positions(tiles, plan.animal)
        ],
        reserved,
    )
    carrying_wheat = int(inventory.get("WHEAT", 0)) > 0
    hungry = [p for p in animals if not tiles[p[1]][p[0]].get("fed_today", False)]
    if carrying_wheat and hungry:
        target = choose(hungry)
        return UnitPlan(["FEED"] if position == target else _route(tiles, position, target), target)

    carrying_fertilizer = int(inventory.get("FERTILIZER", 0)) > 0
    fertilizer_targets = _available(
        positions_matching(
            tiles,
            lambda tile: isinstance(tile, dict)
            and tile.get("kind") == "PLANT"
            and tile.get("crop") in policy.fertilizer.target_crops
            and int(tile.get("fertilized_until_day", -1)) < day,
        ),
        reserved,
    )
    if carrying_fertilizer and policy.fertilizer.enabled and fertilizer_targets:
        target = choose(fertilizer_targets)
        return UnitPlan(["FERTILIZE"] if position == target else _route(tiles, position, target), target)

    if sum(max(0, int(amount)) for amount in inventory.values()) > 0:
        target = choose(shed_access_positions(len(tiles)))
        if target is None:
            return UnitPlan(["PASS"])
        action = ["DROP"] if position == target else _route(tiles, position, target)
        return UnitPlan(action, target)

    # A unit standing on a configured animal services it before leaving for
    # the shed; otherwise the pickup cascade below starves CARE/HARVEST.
    if (
        position not in reserved
        and isinstance(current_tile, dict)
        and "animal" in current_tile
    ):
        on_tile_plan = plans_by_animal.get(str(current_tile.get("animal")))
        if on_tile_plan is not None:
            if int(current_tile.get("yield_units", 0)) > 0:
                return UnitPlan(["HARVEST"], position)
            if on_tile_plan.collect_fertilizer and current_tile.get("fertilizer_available", False):
                return UnitPlan(["COLLECT_FERTILIZER"], position)
            if (on_tile_plan.care and current_tile.get("fed_today", False)
                    and not current_tile.get("cared_today", False)):
                return UnitPlan(["CARE"], position)

    # Productive shed pickups take priority over ordinary crop work. The
    # inventory itself records the intent on subsequent turns.
    shed_tiles = shed_access_positions(len(tiles))
    at_shed = position in shed_tiles
    for plan in herd_plans:
        if plan.target_count <= 0:
            continue
        empty_for_plan = _available(
            structure_positions(tiles, plan.structure, occupied=False), reserved
        )
        placed = len(animal_positions(tiles, plan.animal))
        if (
            placed < plan.target_count
            and empty_for_plan
            and int(stored.get(plan.animal, 0)) > 0
        ):
            target = choose(shed_tiles)
            return UnitPlan(["PICKUP", plan.animal] if at_shed else _route(tiles, position, target), target)
    if hungry and int(stored.get("WHEAT", 0)) > 0:
        target = choose(shed_tiles)
        if at_shed:
            quantity = min(len(hungry), int(stored.get("WHEAT", 0)))
            return UnitPlan(["PICKUP", "WHEAT", quantity], target)
        return UnitPlan(_route(tiles, position, target), target)
    if policy.fertilizer.enabled and fertilizer_targets and int(stored.get("FERTILIZER", 0)) > 0:
        target = choose(shed_tiles)
        return UnitPlan(["PICKUP", "FERTILIZER"] if at_shed else _route(tiles, position, target), target)

    if position not in reserved and isinstance(current_tile, dict):
        if "animal" in current_tile:
            animal_plan = plans_by_animal.get(
                str(current_tile.get("animal")),
                herd_plans[0] if herd_plans else policy.animal,
            )
            if int(current_tile.get("yield_units", 0)) > 0:
                return UnitPlan(["HARVEST"], position)
            if animal_plan.collect_fertilizer and current_tile.get("fertilizer_available", False):
                return UnitPlan(["COLLECT_FERTILIZER"], position)
            if (animal_plan.care and current_tile.get("fed_today", False)
                    and not current_tile.get("cared_today", False)):
                return UnitPlan(["CARE"], position)
            return UnitPlan(["PASS"], position)
        crop_plan = crop_plans.get(current_tile.get("crop"))
        if crop_plan is not None:
            age = day - int(current_tile.get("planted_day", day))
            if not current_tile.get("watered_today", False):
                return UnitPlan(["WATER"], position)
            if (
                age >= crop_plan.harvest_age_days
                and int(current_tile.get("yield_units", 0)) > 0
            ):
                return UnitPlan(["HARVEST"], position)

    target = choose(_available(harvestable_positions(tiles, day, policy), reserved))
    if target is not None:
        return UnitPlan(_route(tiles, position, target), target)

    # Buildings are created only when the configured animal chain needs them.
    # Species sharing a structure type (COW/SHEEP → PASTURE) pool their needs.
    structure_needs: dict[str, list] = {}
    for plan in herd_plans:
        if plan.target_count > 0:
            structure_needs.setdefault(plan.structure, []).append(plan)
    for structure, plans in structure_needs.items():
        required = sum(plan.target_count for plan in plans)
        build_deadline = max(plan.last_purchase_day for plan in plans)
        existing_structures = len(structure_positions(tiles, structure))
        if (
            required > existing_structures + builds.get(structure, 0)
            and day <= build_deadline
        ):
            if current_tile is None and position not in reserved:
                return UnitPlan([f"BUILD_{structure}"], position)
            target = choose(_available(empty_positions(tiles), reserved))
            if target is not None:
                return UnitPlan(_route(tiles, position, target), target)

    target = choose(_available(unwatered_positions(tiles, policy), reserved))
    if target is not None:
        return UnitPlan(_route(tiles, position, target), target)

    # Weeds permanently consume planting capacity until explicitly dug out.
    weeds = _available(weed_positions(tiles), reserved)
    if isinstance(current_tile, dict) and current_tile.get("kind") == "WEED":
        return UnitPlan(["DIG"], position)
    if weeds:
        target = choose(weeds)
        return UnitPlan(_route(tiles, position, target), target)

    crop = next_crop_to_plant(tiles, seeds, day, policy, planned)
    if crop is None:
        return UnitPlan(["PASS"])
    if current_tile is None and position not in reserved:
        return UnitPlan(["PLANT", crop], position, crop)

    target = choose(_available(empty_positions(tiles), reserved))
    if target is not None:
        return UnitPlan(_route(tiles, position, target), target)
    return UnitPlan(["PASS"])


def assign_unit_actions(
    *,
    tiles: list[list[Tile]],
    positions: list[Position],
    inventories: list[dict[str, int]],
    seeds: dict[str, int],
    shed: dict[str, int] | None = None,
    day: int,
    policy: FarmPolicy,
    prices: dict[str, int] | None = None,
    hour: int = 0,
    task_queue: PersistentTaskQueue | None = None,
    execution: ExecutionOptions | None = None,
    allowed_task_kinds: set[str] | None = None,
    chain_priority_multipliers: dict[str, float] | None = None,
    unit_chain_preferences: dict[int, str] | None = None,
    unit_task_multipliers_override: dict[int, dict[str, float]] | None = None,
    interrupt_margin: float = 0.0,
    fallback_to_local: bool = True,
    task_generation_options: dict[str, int] | None = None,
    quadrant_assignment_mode: str | None = None,
) -> list[Action]:
    execution = execution or policy.execution
    ledger = SchedulingLedger.from_state(seeds, shed)
    actions: list[Action] = []
    global_assignments = {}
    if policy.global_task_scheduling and task_queue is not None:
        task_queue.refresh(
            tiles=tiles,
            seeds=seeds,
            day=day,
            hour=hour,
            policy=policy,
            prices=prices or {},
            positions=positions,
            inventories=inventories,
            shed=shed,
            batch_limits=task_generation_options,
        )
        eligible_units = None
        if execution.transport_priority:
            # A carrying unit has an unfinished transport obligation. It must
            # not be assigned a new field task before reaching the Shed.
            def carried_value(inventory: dict[str, int]) -> float:
                return sum(
                    max(0, int(amount)) * float((prices or {}).get(product, 0))
                    for product, amount in inventory.items()
                )
            eligible_units = {
                index for index, inventory in enumerate(inventories)
                if carried_value(inventory) < execution.transport_value_threshold
                if any(max(0, int(amount)) for amount in inventory.values())
            } | {
                index for index, inventory in enumerate(inventories)
                if not any(max(0, int(amount)) for amount in inventory.values())
            }
        elif (
            execution.transport_priority_from_day is not None
            and day >= execution.transport_priority_from_day
        ):
            eligible_units = {
                index
                for index, inventory in enumerate(inventories)
                if not any(max(0, int(amount)) for amount in inventory.values())
            }
        global_assignments = task_queue.assign(
            positions=positions,
            current_step=day * 24 + hour,
            persistent_bonus=(
                policy.persistent_task_bonus
                if execution.persistent_task_bonus is None
                else execution.persistent_task_bonus
            ),
            eligible_units=eligible_units,
            require_feasible=execution.feasible_deadlines,
            inventories=inventories,
            value_gated_chains=execution.value_gated_chains,
            deadline_weight=execution.deadline_weight,
            travel_cost_weight=execution.travel_cost_weight,
            task_switch_penalty=execution.task_switch_penalty,
            reservation_retention_bonus=execution.reservation_retention_bonus,
            day_end_feasibility_margin=execution.day_end_feasibility_margin,
            chain_commitment_hours=execution.chain_commitment_hours,
            task_priority_multipliers=(
                dict(execution.task_priority_multipliers)
                if execution.task_priority_multipliers else None
            ),
            unit_task_multipliers=(unit_task_multipliers_override or worker_task_multipliers(
                execution.worker_role_mode, len(positions),
            )),
            allowed_task_kinds=allowed_task_kinds,
            chain_priority_multipliers=chain_priority_multipliers,
            unit_chain_preferences=unit_chain_preferences,
            interrupt_margin=interrupt_margin,
        )
        if execution.reserve_targets:
            # Fallback planning must see targets already claimed globally;
            # otherwise it can independently choose the same tile.
            ledger.reserved_targets.update(
                task.target for task in global_assignments.values()
            )
    if not policy.quadrant_scheduling or quadrant_assignment_mode == "nearest":
        quadrant_assignments = [None] * len(positions)
    elif quadrant_assignment_mode == "fixed":
        quadrant_assignments = [None, *(QUADRANTS[(index - 1) % len(QUADRANTS)] for index in range(1, len(positions)))]
    else:
        quadrant_assignments = assign_worker_quadrants(tiles, len(positions))

    for index, position in enumerate(positions):
        task = global_assignments.get(index)
        unit_plan: UnitPlan | None = None
        if task is not None:
            # The engine atomically rejects ALL PLANT requests for a crop when
            # they exceed seed stock, so never emit a global PLANT the ledger
            # cannot pay for; let the unit re-plan through the fallback.
            if (
                task.kind == "PLANT"
                and task.crop is not None
                and int(ledger.seeds.get(task.crop, 0)) <= 0
            ):
                task = None
            else:
                unit_plan = UnitPlan(
                    task_queue.action_for(task, position=position, tiles=tiles),
                    task.target,
                    task.crop if task.kind == "PLANT" else None,
                )
        if unit_plan is None:
            unit_plan = plan_unit_action(
                tiles=tiles,
                position=position,
                inventory=inventories[index] if index < len(inventories) else {},
                seeds=ledger.seeds,
                shed=ledger.shed,
                day=day,
                policy=policy,
                reserved_targets=ledger.reserved_targets,
                planned_plants=ledger.planned_plants,
                planned_builds=ledger.planned_builds,
                preferred_quadrant=quadrant_assignments[index],
            ) if fallback_to_local else UnitPlan(["PASS"])
        actions.append(unit_plan.action)
        ledger.commit(unit_plan)
    return actions


def farmer_action(
    *, tiles, position, inventory, seeds, day, policy
) -> Action:
    return plan_unit_action(
        tiles=tiles,
        position=position,
        inventory=inventory,
        seeds=seeds,
        day=day,
        policy=policy,
    ).action
