"""Classify a unit PASS using visible, reachable work rather than raw idleness."""

from dataclasses import dataclass
from typing import Any

from .board import manhattan_distance


@dataclass(frozen=True)
class PassAssessment:
    category: str
    nearest_work_distance: int | None


def visible_work_positions(
    obs: dict[str, Any], player: int,
) -> list[tuple[int, int]]:
    """Return work visible on the board, irrespective of policy.

    This broad detector is useful as an early warning signal, but cannot prove
    a scheduler bug: the selected policy may exclude a crop, lack an input,
    or have allocated the work to another unit.  ``execution_diagnostics``
    adds those policy-aware distinctions.
    """
    farms = obs.get("farms", [])
    farm = farms[player] if player < len(farms) else {}
    positions = []
    for y, row in enumerate(farm.get("tiles", []) or []):
        for x, tile in enumerate(row):
            if isinstance(tile, dict):
                if tile.get("kind") == "WEED":
                    positions.append((x, y))
                elif tile.get("kind") == "PLANT" and (
                    not tile.get("watered_today", True)
                    or int(tile.get("yield_units", 0) or 0) > 0
                ):
                    positions.append((x, y))
                elif "animal" in tile and (
                    not tile.get("fed_today", True)
                    or int(tile.get("yield_units", 0) or 0) > 0
                    or tile.get("fertilizer_available", False)
                ):
                    positions.append((x, y))
    return positions


def assess_pass(
    obs: dict[str, Any], *, unit: int, position: tuple[int, int], inventory: dict[str, int]
) -> PassAssessment:
    """Explain whether a PASS had visible work reachable before the day ended.

    ``pass_transport_pending`` is intentionally not called avoidable: a unit
    carrying an item may need a dedicated transport chain, and this auditor
    cannot infer whether a Shed route was blocked without a transition.
    """
    if any(int(amount) > 0 for amount in inventory.values()):
        return PassAssessment("pass_transport_pending", None)
    player = int(obs.get("player", 0))
    candidates = visible_work_positions(obs, player)
    if not candidates:
        return PassAssessment("pass_no_visible_work", None)
    nearest = min(manhattan_distance(position, target) for target in candidates)
    hour = int(obs.get("hour", 0))
    # Arriving and directly servicing a tile require distance + one action.
    if nearest + 1 <= 24 - hour:
        return PassAssessment("pass_reachable_work", nearest)
    return PassAssessment("pass_work_not_reachable_today", nearest)
