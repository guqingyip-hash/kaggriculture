"""Unit-task scheduling and market planning."""

from .board import (
    crop_positions,
    empty_positions,
    harvestable_positions,
    is_valid_position,
    move_toward,
    nearest,
    plan_by_crop,
    shed_access_positions,
    unwatered_positions,
)
from .models import Action, FarmPolicy, Position, Tile, UnitPlan


def fibonacci_hire_cost(hires_today: int, multiplier: int = 1) -> int:
    a, b = 1, 1
    for _ in range(max(0, int(hires_today))):
        a, b = b, a + b
    return int(multiplier) * a


def should_hire(
    *, money: float, hires_today: int, day: int, hour: int, policy: FarmPolicy
) -> bool:
    if policy.max_hands_per_day <= 0 or hires_today >= policy.max_hands_per_day:
        return False
    if day > policy.last_hiring_day or hour != 0:
        return False
    return money - fibonacci_hire_cost(hires_today) >= policy.minimum_cash_after_hire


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
    day: int,
    policy: FarmPolicy,
    reserved_targets: set[Position] | None = None,
    planned_plants: dict[str, int] | None = None,
) -> UnitPlan:
    reserved = reserved_targets if reserved_targets is not None else set()
    planned = planned_plants if planned_plants is not None else {}
    if not is_valid_position(tiles, position):
        return UnitPlan(["PASS"])

    current_tile = tiles[position[1]][position[0]]
    crop_plans = plan_by_crop(policy)

    if sum(max(0, int(amount)) for amount in inventory.values()) > 0:
        target = nearest(position, shed_access_positions(len(tiles)))
        if target is None:
            return UnitPlan(["PASS"])
        action = ["DROP"] if position == target else move_toward(position, target)
        return UnitPlan(action, target)

    if position not in reserved and isinstance(current_tile, dict):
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

    target = nearest(
        position,
        _available(harvestable_positions(tiles, day, policy), reserved),
    )
    if target is not None:
        return UnitPlan(move_toward(position, target), target)

    target = nearest(
        position,
        _available(unwatered_positions(tiles, policy), reserved),
    )
    if target is not None:
        return UnitPlan(move_toward(position, target), target)

    crop = next_crop_to_plant(tiles, seeds, day, policy, planned)
    if crop is None:
        return UnitPlan(["PASS"])
    if current_tile is None and position not in reserved:
        return UnitPlan(["PLANT", crop], position, crop)

    target = nearest(position, _available(empty_positions(tiles), reserved))
    if target is not None:
        return UnitPlan(move_toward(position, target), target)
    return UnitPlan(["PASS"])


def assign_unit_actions(
    *,
    tiles: list[list[Tile]],
    positions: list[Position],
    inventories: list[dict[str, int]],
    seeds: dict[str, int],
    day: int,
    policy: FarmPolicy,
) -> list[Action]:
    reserved_targets: set[Position] = set()
    planned_plants: dict[str, int] = {}
    available_seeds = {crop: int(count) for crop, count in seeds.items()}
    actions: list[Action] = []

    for index, position in enumerate(positions):
        unit_plan = plan_unit_action(
            tiles=tiles,
            position=position,
            inventory=inventories[index] if index < len(inventories) else {},
            seeds=available_seeds,
            day=day,
            policy=policy,
            reserved_targets=reserved_targets,
            planned_plants=planned_plants,
        )
        actions.append(unit_plan.action)
        if unit_plan.target is not None:
            reserved_targets.add(unit_plan.target)
        if unit_plan.planted_crop is not None and unit_plan.action[0] == "PLANT":
            crop = unit_plan.planted_crop
            available_seeds[crop] = max(0, available_seeds.get(crop, 0) - 1)
            planned_plants[crop] = planned_plants.get(crop, 0) + 1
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


def market_actions(
    *,
    money: float,
    shed: dict[str, int],
    seeds: dict[str, int],
    tiles: list[list[Tile]],
    day: int,
    policy: FarmPolicy,
    hour: int = 0,
    hires_today: int = 0,
) -> list[Action]:
    actions: list[Action] = []
    remaining_money = int(money)
    planned_hires = int(hires_today)
    while should_hire(
        money=remaining_money,
        hires_today=planned_hires,
        day=day,
        hour=hour,
        policy=policy,
    ):
        actions.append(["HIRE"])
        remaining_money -= fibonacci_hire_cost(planned_hires)
        planned_hires += 1

    for crop_plan in policy.crops:
        stored = int(shed.get(crop_plan.crop, 0))
        if stored > 0:
            actions.append(["SELL", crop_plan.crop, stored])

    for crop_plan in policy.crops:
        if day > crop_plan.last_planting_day:
            continue
        active = len(crop_positions(tiles, crop_plan.crop))
        deficit = max(
            0,
            crop_plan.target_plots
            - active
            - int(seeds.get(crop_plan.crop, 0)),
        )
        quantity = min(deficit, remaining_money // crop_plan.seed_price)
        if quantity > 0:
            actions.append(["BUY_SEED", crop_plan.crop, quantity])
            remaining_money -= quantity * crop_plan.seed_price
    return actions

