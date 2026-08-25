"""Deterministic Kaggriculture wheat baseline using official local fields."""

from dataclasses import dataclass
from typing import Any

Position = tuple[int, int]
Action = list[Any]
Tile = Any


@dataclass(frozen=True)
class WheatPolicy:
    """Strategy choices; these are not claimed to be environment rules."""

    target_plots: int = 4
    seed_price: int = 10
    harvest_age_days: int = 4
    last_planting_day: int = 25


POLICY = WheatPolicy()


def manhattan_distance(a: Position, b: Position) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def move_toward(current: Position, target: Position) -> Action:
    current_x, current_y = current
    target_x, target_y = target
    if current_x < target_x:
        return ["EAST"]
    if current_x > target_x:
        return ["WEST"]
    if current_y < target_y:
        return ["SOUTH"]
    if current_y > target_y:
        return ["NORTH"]
    return ["PASS"]


def positions_matching(tiles: list[list[Tile]], predicate: Any) -> list[Position]:
    positions: list[Position] = []
    for y, row in enumerate(tiles):
        for x, tile in enumerate(row):
            if predicate(tile):
                positions.append((x, y))
    return positions


def nearest(current: Position, positions: list[Position]) -> Position | None:
    if not positions:
        return None
    return min(positions, key=lambda position: manhattan_distance(current, position))


def is_wheat(tile: Tile) -> bool:
    return (
        isinstance(tile, dict)
        and tile.get("kind") == "PLANT"
        and tile.get("crop") == "WHEAT"
    )


def wheat_positions(tiles: list[list[Tile]]) -> list[Position]:
    return positions_matching(tiles, is_wheat)


def unwatered_wheat_positions(tiles: list[list[Tile]]) -> list[Position]:
    return positions_matching(
        tiles,
        lambda tile: is_wheat(tile) and not tile.get("watered_today", False),
    )


def harvestable_wheat_positions(
    tiles: list[list[Tile]], day: int, harvest_age_days: int
) -> list[Position]:
    return positions_matching(
        tiles,
        lambda tile: (
            is_wheat(tile)
            and day - int(tile.get("planted_day", day)) >= harvest_age_days
            and int(tile.get("yield_units", 0)) > 0
        ),
    )


def empty_positions(tiles: list[list[Tile]]) -> list[Position]:
    return positions_matching(tiles, lambda tile: tile is None)


def shed_access_positions(board_size: int) -> list[Position]:
    """Official centre positions from which DROP and PICKUP are legal."""

    half = board_size // 2
    return [(half - 1, half - 1), (half, half - 1), (half - 1, half), (half, half)]


def farmer_action(
    *,
    tiles: list[list[Tile]],
    position: Position,
    inventory: dict[str, int],
    wheat_seeds: int,
    day: int,
    policy: WheatPolicy = POLICY,
) -> Action:
    board_size = len(tiles)
    current_tile = tiles[position[1]][position[0]]

    if sum(max(0, int(amount)) for amount in inventory.values()) > 0:
        shed_target = nearest(position, shed_access_positions(board_size))
        if position == shed_target:
            return ["DROP"]
        return move_toward(position, shed_target)

    if is_wheat(current_tile):
        age = day - int(current_tile.get("planted_day", day))
        if not current_tile.get("watered_today", False):
            return ["WATER"]
        if age >= policy.harvest_age_days and int(current_tile.get("yield_units", 0)) > 0:
            return ["HARVEST"]

    mature_target = nearest(
        position,
        harvestable_wheat_positions(tiles, day, policy.harvest_age_days),
    )
    if mature_target is not None:
        return move_toward(position, mature_target)

    water_target = nearest(position, unwatered_wheat_positions(tiles))
    if water_target is not None:
        return move_toward(position, water_target)

    active_wheat = len(wheat_positions(tiles))
    can_expand = active_wheat < policy.target_plots and day <= policy.last_planting_day
    if current_tile is None and wheat_seeds > 0 and can_expand:
        return ["PLANT", "WHEAT"]

    if wheat_seeds > 0 and can_expand:
        empty_target = nearest(position, empty_positions(tiles))
        if empty_target is not None:
            return move_toward(position, empty_target)

    return ["PASS"]


def market_actions(
    *,
    money: float,
    stored_wheat: int,
    wheat_seeds: int,
    active_wheat: int,
    day: int,
    policy: WheatPolicy = POLICY,
) -> list[Action]:
    actions: list[Action] = []
    if stored_wheat > 0:
        actions.append(["SELL", "WHEAT", stored_wheat])

    if day <= policy.last_planting_day:
        seed_deficit = max(0, policy.target_plots - active_wheat - wheat_seeds)
        affordable = max(0, int(money) // policy.seed_price)
        seeds_to_buy = min(seed_deficit, affordable)
        if seeds_to_buy > 0:
            actions.append(["BUY_SEED", "WHEAT", seeds_to_buy])
    return actions


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    """Kaggle submission entry point."""

    player = int(obs["player"])
    farm = obs["farms"][player]
    private = obs.get("private", {})
    tiles = farm["tiles"]
    position = (int(farm["farmer"][0]), int(farm["farmer"][1]))
    day = int(obs.get("day", 0))
    inventories = private.get("inventories", [])
    inventory = inventories[0] if inventories else {}
    seeds = private.get("seeds", {})
    shed = private.get("shed", {})
    wheat_seeds = int(seeds.get("WHEAT", 0))
    stored_wheat = int(shed.get("WHEAT", 0))
    active_wheat = len(wheat_positions(tiles))

    return {
        "farmer": farmer_action(
            tiles=tiles,
            position=position,
            inventory=inventory,
            wheat_seeds=wheat_seeds,
            day=day,
        ),
        "hands": [["PASS"] for _ in farm.get("hands", [])],
        "market": market_actions(
            money=float(farm["money"]),
            stored_wheat=stored_wheat,
            wheat_seeds=wheat_seeds,
            active_wheat=active_wheat,
            day=day,
        ),
    }
