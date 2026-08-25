"""Four-quadrant, high-value production challenger for iteration two."""

from farm_agent.controller import agent_with_policy
from farm_agent.models import (AnimalPlan, CropPlan, FarmPolicy, LandPlan,
                               SellingPlan)


LAND_EXPANSION_POLICY = FarmPolicy(
    crops=(
        CropPlan("MELON", 16, 80, 12, 17),
        CropPlan("WHEAT", 4, 10, 2, 26),
        CropPlan("TOMATO", 4, 50, 8, 18),
        CropPlan("STRAWBERRY", 4, 100, 10, 18),
    ),
    max_hands_per_day=10,
    minimum_cash_after_hire=1200,
    last_hiring_day=28,
    selling=SellingPlan(
        minimum_price_ratio=0.0,
        liquidate_from_day=27,
        shed_pressure_limit=80,
    ),
    animal=AnimalPlan(
        target_count=0,
        last_purchase_day=18,
        care=True,
        collect_fertilizer=True,
    ),
    land=LandPlan(
        target_quadrants=3,
        minimum_cash_after_purchase=1500,
        earliest_purchase_day=0,
        last_purchase_day=15,
    ),
    operating_cash_reserve=1500,
)


def agent(obs):
    return agent_with_policy(obs, LAND_EXPANSION_POLICY)
