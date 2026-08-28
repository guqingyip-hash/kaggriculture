"""Observational daily capital-flow ledger for experiment comparisons.

The environment exposes snapshots rather than complete bookkeeping.  Changes
in money are consequently labelled ``net_cash_change``, not profit, and stock
and capacity are recorded alongside them.
"""

from dataclasses import asdict, dataclass
from typing import Any

from .board import animal_positions, crop_positions
from .state import AgentState


@dataclass(frozen=True)
class DailyCapitalSnapshot:
    day: int
    hour: int
    money: float
    hands: int
    quadrants: int
    crop_plots: dict[str, int]
    animals: dict[str, int]
    seed_units: int
    shed_units: int
    inventory_units: int


def snapshot(obs: dict[str, Any]) -> DailyCapitalSnapshot:
    """Extract a comparable day-start state from an official observation."""
    state = AgentState.from_observation(obs)
    return DailyCapitalSnapshot(
        day=state.day, hour=state.hour, money=state.money,
        hands=max(0, len(state.positions) - 1),
        quadrants=len(state.unlocked_quadrants),
        crop_plots={crop: len(crop_positions(state.tiles, crop)) for crop in (
            "WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON")},
        animals={animal: len(animal_positions(state.tiles, animal)) for animal in (
            "GOOSE", "COW", "SHEEP")},
        seed_units=sum(max(0, int(value)) for value in state.seeds.values()),
        shed_units=sum(max(0, int(value)) for value in state.shed.values()),
        inventory_units=sum(max(0, int(value)) for inventory in state.inventories
                            for value in inventory.values()),
    )


def daily_rows(snapshots: list[DailyCapitalSnapshot]) -> list[dict[str, Any]]:
    """Serialize chronological snapshots with observational day deltas."""
    rows: list[dict[str, Any]] = []
    previous: DailyCapitalSnapshot | None = None
    for current in snapshots:
        row = asdict(current)
        row["net_cash_change"] = None if previous is None else round(current.money - previous.money, 2)
        row["hand_change"] = None if previous is None else current.hands - previous.hands
        row["quadrant_change"] = None if previous is None else current.quadrants - previous.quadrants
        rows.append(row)
        previous = current
    return rows


def daily_peak_rows(snapshots: list[DailyCapitalSnapshot]) -> list[dict[str, Any]]:
    """Summarize hourly snapshots without erasing day-worker capacity.

    Hired hands exist during the day and reset at the following day boundary.
    Sampling only hour zero would therefore report zero workers even for an
    agent that hired aggressively.  Cash is reported from the day's earliest
    observation, while capacity/stock values have both start and peak forms.
    """
    grouped: dict[int, list[DailyCapitalSnapshot]] = {}
    for item in snapshots:
        grouped.setdefault(item.day, []).append(item)
    starts = [min(group, key=lambda item: item.hour) for _, group in sorted(grouped.items())]
    rows = daily_rows(starts)
    for row, (_, group) in zip(rows, sorted(grouped.items())):
        row["peak_hands"] = max(item.hands for item in group)
        row["peak_quadrants"] = max(item.quadrants for item in group)
        row["peak_crop_plots"] = {
            crop: max(item.crop_plots[crop] for item in group)
            for crop in row["crop_plots"]
        }
        row["peak_animals"] = {
            animal: max(item.animals[animal] for item in group)
            for animal in row["animals"]
        }
    return rows
