"""Deterministic shortest-path routing for farm units."""

from collections import deque

from .models import Action, Position, Tile

MOVES = (("EAST", 1, 0), ("WEST", -1, 0),
         ("SOUTH", 0, 1), ("NORTH", 0, -1))


def next_route_action(
    tiles: list[list[Tile]], current: Position, target: Position
) -> Action:
    """Return the first action on a shortest in-bounds route."""
    if current == target or not tiles:
        return ["PASS"]
    queue = deque([(current, None)])
    visited = {current}
    while queue:
        (x, y), first_action = queue.popleft()
        for operation, dx, dy in MOVES:
            nxt = (x + dx, y + dy)
            nx, ny = nxt
            if not (0 <= ny < len(tiles) and 0 <= nx < len(tiles[ny])):
                continue
            if nxt in visited:
                continue
            next_first = first_action or operation
            if nxt == target:
                return [next_first]
            visited.add(nxt)
            queue.append((nxt, next_first))
    return ["PASS"]
