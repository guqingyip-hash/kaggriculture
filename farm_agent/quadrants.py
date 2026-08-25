"""Quadrant geometry, workload estimation, and stable worker assignment."""

from collections import Counter

from .models import Position, Tile

QUADRANTS = ("NW", "NE", "SW", "SE")


def quadrant_of(position: Position, board_size: int) -> str:
    x, y = position
    half = board_size // 2
    return ("N" if y < half else "S") + ("W" if x < half else "E")


def quadrant_workloads(tiles: list[list[Tile]]) -> dict[str, int]:
    """Estimate immediate work; urgent plant care dominates empty capacity."""
    workloads = {name: 0 for name in QUADRANTS}
    for y, row in enumerate(tiles):
        for x, tile in enumerate(row):
            if tile == "LOCKED":
                continue
            quadrant = quadrant_of((x, y), len(tiles))
            if tile is None:
                workloads[quadrant] += 1
            elif isinstance(tile, dict) and tile.get("kind") == "PLANT":
                workloads[quadrant] += 3
                if not tile.get("watered_today", False):
                    workloads[quadrant] += 6
                if int(tile.get("yield_units", 0)) > 0:
                    workloads[quadrant] += 4
    return workloads


def assign_worker_quadrants(
    tiles: list[list[Tile]], worker_count: int
) -> list[str | None]:
    """Keep the farmer global and distribute hands by deterministic workload."""
    if worker_count <= 0:
        return []
    workloads = quadrant_workloads(tiles)
    unlocked = [
        name for name in QUADRANTS
        if any(
            tile != "LOCKED" and quadrant_of((x, y), len(tiles)) == name
            for y, row in enumerate(tiles) for x, tile in enumerate(row)
        )
    ]
    assignments: list[str | None] = [None]
    if not unlocked:
        return [None] * worker_count
    allocated: Counter[str] = Counter()
    for _ in range(worker_count - 1):
        chosen = max(
            unlocked,
            key=lambda name: (workloads[name] / (allocated[name] + 1),
                              -QUADRANTS.index(name)),
        )
        assignments.append(chosen)
        allocated[chosen] += 1
    return assignments


def prefer_quadrant(
    current: Position,
    candidates: list[Position],
    board_size: int,
    preferred: str | None,
) -> Position | None:
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda target: (
            0 if preferred is None or quadrant_of(target, board_size) == preferred else 20,
            abs(current[0] - target[0]) + abs(current[1] - target[1]),
            target[1], target[0],
        ),
    )
