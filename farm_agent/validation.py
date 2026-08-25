"""Submission-boundary validation and safe action normalization."""

from typing import Any

from .models import Action, Position, Tile

MOVE_OPS = {"NORTH", "SOUTH", "EAST", "WEST"}
ZERO_ARG_OPS = {
    "PASS", "DROP", "WATER", "HARVEST", "FERTILIZE", "DIG",
    "BUILD_COOP", "BUILD_PASTURE", "FEED", "COLLECT_FERTILIZER", "CARE",
}
MARKET_OPS = {
    "HIRE", "BUY_LAND", "BUY_SEED", "BUY_PRODUCT", "BUY_ANIMAL", "SELL"
}
CROPS = {"WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON"}
ANIMALS = {"GOOSE", "COW", "SHEEP"}
PRODUCTS = CROPS | {"EGG", "MILK", "WOOL", "FERTILIZER"}


def validate_unit_action(
    action: Any, *, position: Position, tiles: list[list[Tile]]
) -> Action:
    if not isinstance(action, list) or not action or not isinstance(action[0], str):
        return ["PASS"]
    op = action[0]
    if op in MOVE_OPS:
        if len(action) != 1:
            return ["PASS"]
        x, y = position
        dx, dy = {"EAST": (1, 0), "WEST": (-1, 0),
                  "SOUTH": (0, 1), "NORTH": (0, -1)}[op]
        nx, ny = x + dx, y + dy
        return action if 0 <= ny < len(tiles) and 0 <= nx < len(tiles[ny]) else ["PASS"]
    if op in ZERO_ARG_OPS:
        return action if len(action) == 1 else ["PASS"]
    if op == "PLANT":
        return action if len(action) == 2 and action[1] in CROPS else ["PASS"]
    if op in {"PICKUP", "PLACE"}:
        if len(action) == 2 and isinstance(action[1], str):
            return action
        if (len(action) == 3 and isinstance(action[1], str)
                and isinstance(action[2], int) and action[2] > 0):
            return action
        return ["PASS"]
    return ["PASS"]


def validate_market_actions(actions: Any, max_orders: int = 10) -> list[Action]:
    if not isinstance(actions, list):
        return []
    valid: list[Action] = []
    for action in actions[:max_orders]:
        if not isinstance(action, list) or not action or action[0] not in MARKET_OPS:
            continue
        if action[0] in {"HIRE", "BUY_LAND"} and len(action) == 1:
            valid.append(action)
        elif (action[0] not in {"HIRE", "BUY_LAND"} and len(action) == 3
              and isinstance(action[1], str)
              and isinstance(action[2], int) and action[2] > 0):
            op, item, _ = action
            legal_item = (
                (op == "BUY_SEED" and item in CROPS)
                or (op == "BUY_PRODUCT" and item in {"WHEAT", "FERTILIZER"})
                or (op == "BUY_ANIMAL" and item in ANIMALS)
                or (op == "SELL" and item in PRODUCTS)
            )
            if legal_item:
                valid.append(action)
    return valid


def validate_submission(
    submission: dict[str, Any], *, positions: list[Position],
    tiles: list[list[Tile]], max_market_orders: int = 10
) -> dict[str, list[Any]]:
    hands = submission.get("hands", [])
    if not isinstance(hands, list):
        hands = []
    proposed = [submission.get("farmer", ["PASS"]), *hands]
    normalized = [
        validate_unit_action(
            proposed[i] if i < len(proposed) else ["PASS"],
            position=position, tiles=tiles,
        )
        for i, position in enumerate(positions)
    ]
    return {
        "farmer": normalized[0] if normalized else ["PASS"],
        "hands": normalized[1:],
        "market": validate_market_actions(
            submission.get("market", []), max_orders=max_market_orders
        ),
    }
