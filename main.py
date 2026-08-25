"""Deterministic, configurable crop baseline for Kaggriculture."""

from dataclasses import dataclass
from typing import Any

Position = tuple[int, int]
Action = list[Any]
Tile = Any


@dataclass(frozen=True)
class CropPlan:
    crop: str
    target_plots: int
    seed_price: int
    harvest_age_days: int
    last_planting_day: int


@dataclass(frozen=True)
class FarmPolicy:
    crops: tuple[CropPlan, ...]
    max_hands_per_day: int = 0
    minimum_cash_after_hire: int = 0
    last_hiring_day: int = 29


WHEAT_4 = FarmPolicy((CropPlan("WHEAT", 4, 10, 4, 25),))
CARROT_4 = FarmPolicy((CropPlan("CARROT", 4, 20, 3, 26),))
MIXED_2X2 = FarmPolicy((
    CropPlan("WHEAT", 2, 10, 4, 25),
    CropPlan("CARROT", 2, 20, 3, 26),
))
ROBUST_W4_C2 = FarmPolicy((
    CropPlan("WHEAT", 4, 10, 4, 24),
    CropPlan("CARROT", 2, 20, 2, 25),
))
POLICY = ROBUST_W4_C2


def manhattan_distance(a: Position, b: Position) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def move_toward(current: Position, target: Position) -> Action:
    if current[0] < target[0]:
        return ["EAST"]
    if current[0] > target[0]:
        return ["WEST"]
    if current[1] < target[1]:
        return ["SOUTH"]
    if current[1] > target[1]:
        return ["NORTH"]
    return ["PASS"]


def positions_matching(tiles: list[list[Tile]], predicate: Any) -> list[Position]:
    return [
        (x, y)
        for y, row in enumerate(tiles)
        for x, tile in enumerate(row)
        if predicate(tile)
    ]


def nearest(current: Position, positions: list[Position]) -> Position | None:
    return min(positions, key=lambda p: manhattan_distance(current, p)) if positions else None


def is_crop(tile: Tile, crop: str) -> bool:
    return (
        isinstance(tile, dict)
        and tile.get("kind") == "PLANT"
        and tile.get("crop") == crop
    )


def crop_positions(tiles: list[list[Tile]], crop: str) -> list[Position]:
    return positions_matching(tiles, lambda tile: is_crop(tile, crop))


def empty_positions(tiles: list[list[Tile]]) -> list[Position]:
    return positions_matching(tiles, lambda tile: tile is None)


def shed_access_positions(board_size: int) -> list[Position]:
    half = board_size // 2
    return [(half - 1, half - 1), (half, half - 1), (half - 1, half), (half, half)]


def plan_by_crop(policy: FarmPolicy) -> dict[str, CropPlan]:
    return {plan.crop: plan for plan in policy.crops}


def fibonacci_hire_cost(hires_today: int, multiplier: int = 1) -> int:
    """Mirror the environment's daily hire-price sequence: 1, 1, 2, 3, ..."""
    a, b = 1, 1
    for _ in range(max(0, int(hires_today))):
        a, b = b, a + b
    return int(multiplier) * a


def should_hire(
    *, money: float, hires_today: int, day: int, hour: int, policy: FarmPolicy
) -> bool:
    """Decide whether to request one hand; the hand becomes usable next turn."""
    if policy.max_hands_per_day <= 0 or hires_today >= policy.max_hands_per_day:
        return False
    if day > policy.last_hiring_day or hour != 0:
        return False
    cost = fibonacci_hire_cost(hires_today)
    return money - cost >= policy.minimum_cash_after_hire


def unwatered_positions(tiles: list[list[Tile]], policy: FarmPolicy) -> list[Position]:
    managed = plan_by_crop(policy)
    return positions_matching(
        tiles,
        lambda tile: (
            isinstance(tile, dict)
            and tile.get("kind") == "PLANT"
            and tile.get("crop") in managed
            and not tile.get("watered_today", False)
        ),
    )


def harvestable_positions(
    tiles: list[list[Tile]], day: int, policy: FarmPolicy
) -> list[Position]:
    plans = plan_by_crop(policy)

    def harvestable(tile: Tile) -> bool:
        if not isinstance(tile, dict) or tile.get("kind") != "PLANT":
            return False
        plan = plans.get(tile.get("crop"))
        return bool(
            plan
            and day - int(tile.get("planted_day", day)) >= plan.harvest_age_days
            and int(tile.get("yield_units", 0)) > 0
        )

    return positions_matching(tiles, harvestable)


def next_crop_to_plant(
    tiles: list[list[Tile]], seeds: dict[str, int], day: int, policy: FarmPolicy,
    planned_plants: dict[str, int] | None = None,
) -> str | None:
    planned_plants = planned_plants or {}
    for plan in policy.crops:
        active = len(crop_positions(tiles, plan.crop)) + planned_plants.get(plan.crop, 0)
        if (
            day <= plan.last_planting_day
            and active < plan.target_plots
            and int(seeds.get(plan.crop, 0)) > 0
        ):
            return plan.crop
    return None


def unit_action_plan(
    *,
    tiles: list[list[Tile]],
    position: Position,
    inventory: dict[str, int],
    seeds: dict[str, int],
    day: int,
    policy: FarmPolicy,
    reserved_targets: set[Position] | None = None,
    planned_plants: dict[str, int] | None = None,
) -> tuple[Action, Position | None, str | None]:
    reserved_targets = reserved_targets or set()
    planned_plants = planned_plants or {}
    if (
        position[1] < 0
        or position[1] >= len(tiles)
        or position[0] < 0
        or position[0] >= len(tiles[position[1]])
    ):
        return ["PASS"], None, None
    current_tile = tiles[position[1]][position[0]]
    plans = plan_by_crop(policy)

    if sum(max(0, int(amount)) for amount in inventory.values()) > 0:
        shed_target = nearest(position, shed_access_positions(len(tiles)))
        action = ["DROP"] if position == shed_target else move_toward(position, shed_target)
        return action, shed_target, None

    if position not in reserved_targets and isinstance(current_tile, dict) and current_tile.get("crop") in plans:
        plan = plans[current_tile["crop"]]
        age = day - int(current_tile.get("planted_day", day))
        if not current_tile.get("watered_today", False):
            return ["WATER"], position, None
        if age >= plan.harvest_age_days and int(current_tile.get("yield_units", 0)) > 0:
            return ["HARVEST"], position, None

    harvest_targets = [
        target for target in harvestable_positions(tiles, day, policy)
        if target not in reserved_targets
    ]
    harvest_target = nearest(position, harvest_targets)
    if harvest_target is not None:
        return move_toward(position, harvest_target), harvest_target, None

    water_targets = [
        target for target in unwatered_positions(tiles, policy)
        if target not in reserved_targets
    ]
    water_target = nearest(position, water_targets)
    if water_target is not None:
        return move_toward(position, water_target), water_target, None

    crop = next_crop_to_plant(tiles, seeds, day, policy, planned_plants)
    if crop is not None and current_tile is None and position not in reserved_targets:
        return ["PLANT", crop], position, crop
    if crop is not None:
        available_empty = [
            target for target in empty_positions(tiles)
            if target not in reserved_targets
        ]
        empty_target = nearest(position, available_empty)
        if empty_target is not None:
            return move_toward(position, empty_target), empty_target, crop
    return ["PASS"], None, None


def farmer_action(
    *,
    tiles: list[list[Tile]],
    position: Position,
    inventory: dict[str, int],
    seeds: dict[str, int],
    day: int,
    policy: FarmPolicy,
) -> Action:
    action, _, _ = unit_action_plan(
        tiles=tiles, position=position, inventory=inventory, seeds=seeds,
        day=day, policy=policy,
    )
    return action


def assign_unit_actions(
    *,
    tiles: list[list[Tile]],
    positions: list[Position],
    inventories: list[dict[str, int]],
    seeds: dict[str, int],
    day: int,
    policy: FarmPolicy,
) -> list[Action]:
    """Greedily assign distinct field targets to farmer first, then hands."""
    reserved_targets: set[Position] = set()
    planned_plants: dict[str, int] = {}
    available_seeds = {crop: int(count) for crop, count in seeds.items()}
    actions: list[Action] = []

    for index, position in enumerate(positions):
        inventory = inventories[index] if index < len(inventories) else {}
        action, target, crop = unit_action_plan(
            tiles=tiles,
            position=position,
            inventory=inventory,
            seeds=available_seeds,
            day=day,
            policy=policy,
            reserved_targets=reserved_targets,
            planned_plants=planned_plants,
        )
        actions.append(action)
        if target is not None:
            reserved_targets.add(target)
        if action and action[0] == "PLANT" and crop is not None:
            available_seeds[crop] = max(0, available_seeds.get(crop, 0) - 1)
            planned_plants[crop] = planned_plants.get(crop, 0) + 1
    return actions


def market_actions(
    *,
    money: float,
    shed: dict[str, int],
    seeds: dict[str, int],
    tiles: list[list[Tile]],
    day: int,
    hour: int = 0,
    hires_today: int = 0,
    policy: FarmPolicy,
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

    for plan in policy.crops:
        stored = int(shed.get(plan.crop, 0))
        if stored > 0:
            actions.append(["SELL", plan.crop, stored])

    for plan in policy.crops:
        if day > plan.last_planting_day:
            continue
        active = len(crop_positions(tiles, plan.crop))
        owned_seeds = int(seeds.get(plan.crop, 0))
        deficit = max(0, plan.target_plots - active - owned_seeds)
        quantity = min(deficit, remaining_money // plan.seed_price)
        if quantity > 0:
            actions.append(["BUY_SEED", plan.crop, quantity])
            remaining_money -= quantity * plan.seed_price
    return actions


def agent_with_policy(obs: dict[str, Any], policy: FarmPolicy) -> dict[str, list[Any]]:
    player = int(obs["player"])
    farm = obs["farms"][player]
    private = obs.get("private", {})
    tiles = farm["tiles"]
    inventories = private.get("inventories", [])
    inventory = inventories[0] if inventories else {}
    seeds = private.get("seeds", {})
    shed = private.get("shed", {})
    position = (int(farm["farmer"][0]), int(farm["farmer"][1]))
    hand_positions = [
        (int(hand[0]), int(hand[1])) for hand in farm.get("hands", [])
    ]
    day = int(obs.get("day", 0))
    hour = int(obs.get("hour", 0))
    unit_actions = assign_unit_actions(
        tiles=tiles,
        positions=[position, *hand_positions],
        inventories=inventories,
        seeds=seeds,
        day=day,
        policy=policy,
    )
    return {
        "farmer": unit_actions[0],
        "hands": unit_actions[1:],
        "market": market_actions(
            money=float(farm["money"]), shed=shed, seeds=seeds,
            tiles=tiles, day=day, hour=hour,
            hires_today=int(farm.get("hires_today", 0)), policy=policy,
        ),
    }


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    return agent_with_policy(obs, POLICY)
