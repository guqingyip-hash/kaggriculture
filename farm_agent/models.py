"""Stable data models and named policies."""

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


@dataclass(frozen=True)
class UnitPlan:
    """One unit action plus the reservations it creates."""

    action: Action
    target: Position | None = None
    planted_crop: str | None = None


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
BALANCED8_THREE_HANDS = FarmPolicy(
    (
        CropPlan("WHEAT", 4, 10, 3, 26),
        CropPlan("CARROT", 4, 20, 3, 25),
    ),
    max_hands_per_day=3,
    minimum_cash_after_hire=500,
    last_hiring_day=25,
)
