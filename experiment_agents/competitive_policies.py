"""Diverse economic policies used by the competitive validation pool."""

from farm_agent.models import (AnimalPlan, CropPlan, FarmPolicy, LandPlan,
                               SellingPlan)


def policy(crops, *, animal=AnimalPlan()):
    return FarmPolicy(
        crops=tuple(crops), max_hands_per_day=8,
        minimum_cash_after_hire=1200, last_hiring_day=28,
        selling=SellingPlan(0.0, 27, 80), animal=animal,
        land=LandPlan(2, 1500, 0, 18), operating_cash_reserve=1500,
    )


HIGH_VALUE_LAND2 = policy((
    CropPlan("MELON", 16, 80, 12, 17),
    CropPlan("TOMATO", 8, 50, 8, 18),
    CropPlan("STRAWBERRY", 8, 100, 10, 18),
))

MELON_SHEEP = policy(
    (CropPlan("MELON", 12, 80, 12, 17),
     CropPlan("WHEAT", 8, 10, 2, 26)),
    animal=AnimalPlan("SHEEP", "PASTURE", 4, 14, True, True),
)

CONTINUOUS = policy((
    CropPlan("STRAWBERRY", 14, 100, 10, 18),
    CropPlan("TOMATO", 10, 50, 8, 18),
))

MELON_PRESSURE = policy((
    CropPlan("MELON", 24, 80, 12, 17),
    CropPlan("WHEAT", 4, 10, 2, 26),
))
