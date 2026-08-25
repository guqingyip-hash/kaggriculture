"""Pure board queries and deterministic movement helpers."""

from collections.abc import Callable

from .models import Action, FarmPolicy, Position, Tile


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


def is_valid_position(tiles: list[list[Tile]], position: Position) -> bool:
    x, y = position
    return 0 <= y < len(tiles) and 0 <= x < len(tiles[y])


def positions_matching(
    tiles: list[list[Tile]], predicate: Callable[[Tile], bool]
) -> list[Position]:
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


def weed_positions(tiles: list[list[Tile]]) -> list[Position]:
    return positions_matching(
        tiles,
        lambda tile: isinstance(tile, dict) and tile.get("kind") == "WEED",
    )


def structure_positions(
    tiles: list[list[Tile]], structure: str, *, occupied: bool | None = None
) -> list[Position]:
    def matches(tile: Tile) -> bool:
        if not isinstance(tile, dict) or tile.get("kind") != structure:
            return False
        has_animal = "animal" in tile
        return occupied is None or has_animal == occupied

    return positions_matching(tiles, matches)


def animal_positions(tiles: list[list[Tile]], animal: str | None = None) -> list[Position]:
    return positions_matching(
        tiles,
        lambda tile: isinstance(tile, dict)
        and "animal" in tile
        and (animal is None or tile.get("animal") == animal),
    )


def shed_access_positions(board_size: int) -> list[Position]:
    half = board_size // 2
    return [(half - 1, half - 1), (half, half - 1), (half - 1, half), (half, half)]


def plan_by_crop(policy: FarmPolicy):
    return {plan.crop: plan for plan in policy.crops}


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
