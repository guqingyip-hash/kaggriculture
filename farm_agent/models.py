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
class SellingPlan:
    """Rules for deciding when stored products become cash."""

    minimum_price_ratio: float = 0.0
    liquidate_from_day: int = 27
    shed_pressure_limit: int = 80


@dataclass(frozen=True)
class FertilizerPlan:
    enabled: bool = False
    target_crops: tuple[str, ...] = ("WHEAT", "CARROT")
    max_stock: int = 0
    maximum_buy_price: int = 100


@dataclass(frozen=True)
class AnimalPlan:
    animal: str = "GOOSE"
    structure: str = "COOP"
    target_count: int = 0
    last_purchase_day: int = 20
    care: bool = True
    collect_fertilizer: bool = True


@dataclass(frozen=True)
class LandPlan:
    """Rules for unlocking the remaining farm quadrants."""

    target_quadrants: int = 1
    minimum_cash_after_purchase: int = 0
    earliest_purchase_day: int = 0
    last_purchase_day: int = 29


@dataclass(frozen=True)
class FarmPolicy:
    crops: tuple[CropPlan, ...]
    max_hands_per_day: int = 0
    minimum_cash_after_hire: int = 0
    last_hiring_day: int = 29
    selling: SellingPlan = SellingPlan()
    fertilizer: FertilizerPlan = FertilizerPlan()
    animal: AnimalPlan = AnimalPlan()
    land: LandPlan = LandPlan()
    operating_cash_reserve: int = 0
    quadrant_scheduling: bool = False
    dynamic_crop_ranking: bool = False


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

# Experimental K-006 composition. It is intentionally not the default until
# evaluation shows that its extra production chain beats the crop baseline.
ECONOMIC_GOOSE = FarmPolicy(
    BALANCED8_THREE_HANDS.crops,
    max_hands_per_day=3,
    minimum_cash_after_hire=500,
    last_hiring_day=25,
    selling=SellingPlan(minimum_price_ratio=0.9, liquidate_from_day=27),
    fertilizer=FertilizerPlan(
        enabled=True,
        target_crops=("WHEAT", "CARROT"),
        max_stock=1,
        maximum_buy_price=100,
    ),
    animal=AnimalPlan(target_count=1, last_purchase_day=18),
)
