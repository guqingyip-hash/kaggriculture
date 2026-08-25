"""Compare requested actions with environment-confirmed state transitions."""

import copy
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

DIRECT_OPS = {
    "PLANT", "WATER", "HARVEST", "DROP", "PICKUP", "FERTILIZE",
    "BUILD_COOP", "BUILD_PASTURE", "DIG", "PLACE", "FEED",
    "COLLECT_FERTILIZER", "CARE",
}
MOVE_OPS = {"NORTH", "SOUTH", "EAST", "WEST"}
PROFIT_RELEVANT_OPS = {
    "PLANT", "WATER", "HARVEST", "FERTILIZE", "FEED", "CARE",
    "COLLECT_FERTILIZER", "BUILD_COOP", "BUILD_PASTURE",
}


def _positions(obs: dict[str, Any]) -> list[tuple[int, int]]:
    player = int(obs.get("player", 0))
    farms = obs.get("farms", [])
    farm = farms[player] if len(farms) > player else {}
    raw = [farm.get("farmer", [-1, -1]), *farm.get("hands", [])]
    return [(int(position[0]), int(position[1])) for position in raw]


def _tile(obs: dict[str, Any], position: tuple[int, int]) -> Any:
    player = int(obs.get("player", 0))
    farms = obs.get("farms", [])
    farm = farms[player] if len(farms) > player else {}
    tiles = farm.get("tiles", [])
    x, y = position
    if 0 <= y < len(tiles) and 0 <= x < len(tiles[y]):
        return tiles[y][x]
    return None


def _private(obs: dict[str, Any]) -> dict[str, Any]:
    return obs.get("private", {}) or {}


def _aggregate_fingerprint(obs: dict[str, Any]) -> tuple[Any, ...]:
    player = int(obs.get("player", 0))
    farm = obs.get("farms", [])[player]
    private = _private(obs)
    market = obs.get("market", {}) or {}
    return (
        float(farm.get("money", 0.0)),
        int(farm.get("hires_today", 0)),
        tuple(farm.get("unlocked_quadrants", [])),
        repr(private.get("shed", {})),
        repr(private.get("seeds", {})),
        repr(market.get("inventory", {})),
    )


@dataclass
class TransitionAuditor:
    requested: Counter[str] = field(default_factory=Counter)
    confirmed: Counter[str] = field(default_factory=Counter)
    previous_observation: dict[str, Any] | None = None
    previous_action: dict[str, Any] | None = None

    def observe(self, observation: dict[str, Any]) -> None:
        if self.previous_observation is not None and self.previous_action is not None:
            self._reconcile(self.previous_observation, self.previous_action, observation)
        self.previous_observation = copy.deepcopy(observation)
        self.previous_action = None

    def submit(self, action: dict[str, Any]) -> None:
        unit_actions = [
            action.get("farmer", ["PASS"]), *action.get("hands", [])
        ]
        for unit_action in unit_actions:
            operation = str(unit_action[0]) if unit_action else "EMPTY"
            self.requested[operation] += 1
        if action.get("market", []):
            self.requested["MARKET_BATCH"] += 1
        self.previous_action = copy.deepcopy(action)

    def _reconcile(
        self,
        before: dict[str, Any],
        action: dict[str, Any],
        after: dict[str, Any],
    ) -> None:
        before_positions = _positions(before)
        after_positions = _positions(after)
        before_inventories = list(_private(before).get("inventories", []))
        after_inventories = list(_private(after).get("inventories", []))
        unit_actions = [
            action.get("farmer", ["PASS"]), *action.get("hands", [])
        ]
        same_day = int(before.get("day", 0)) == int(after.get("day", 0))
        for index, unit_action in enumerate(unit_actions):
            operation = str(unit_action[0]) if unit_action else "EMPTY"
            if operation == "PASS":
                continue
            before_position = (
                before_positions[index] if index < len(before_positions) else (-1, -1)
            )
            after_position = (
                after_positions[index] if index < len(after_positions) else (-1, -1)
            )
            if operation in MOVE_OPS:
                if same_day and before_position != after_position:
                    self.confirmed[operation] += 1
                continue
            if operation in DIRECT_OPS:
                tile_changed = _tile(before, before_position) != _tile(
                    after, before_position
                )
                before_inventory = (
                    before_inventories[index]
                    if index < len(before_inventories) else {}
                )
                after_inventory = (
                    after_inventories[index]
                    if index < len(after_inventories) else {}
                )
                private_changed = before_inventory != after_inventory
                if tile_changed or private_changed:
                    self.confirmed[operation] += 1

        if action.get("market", []):
            if _aggregate_fingerprint(before) != _aggregate_fingerprint(after):
                self.confirmed["MARKET_BATCH"] += 1

    def summary(self) -> dict[str, Any]:
        requested_nonpass = sum(
            count for operation, count in self.requested.items()
            if operation not in {"PASS", "MARKET_BATCH"}
        )
        confirmed_nonpass = sum(
            count for operation, count in self.confirmed.items()
            if operation != "MARKET_BATCH"
        )
        direct_requested = sum(self.requested[op] for op in DIRECT_OPS)
        direct_confirmed = sum(self.confirmed[op] for op in DIRECT_OPS)
        productive_confirmed = sum(
            self.confirmed[op] for op in PROFIT_RELEVANT_OPS
        )
        return {
            "requested": dict(sorted(self.requested.items())),
            "confirmed": dict(sorted(self.confirmed.items())),
            "requested_nonpass": requested_nonpass,
            "confirmed_nonpass": confirmed_nonpass,
            "confirmed_nonpass_rate": (
                round(confirmed_nonpass / requested_nonpass, 4)
                if requested_nonpass else 0.0
            ),
            "direct_work_requested": direct_requested,
            "direct_work_confirmed": direct_confirmed,
            "direct_work_success_rate": (
                round(direct_confirmed / direct_requested, 4)
                if direct_requested else 0.0
            ),
            "profit_relevant_confirmed": productive_confirmed,
        }
