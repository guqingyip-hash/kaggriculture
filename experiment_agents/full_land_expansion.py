"""Experimental four-quadrant variant; retained for utilization research."""

from farm_agent.controller import agent_with_policy
from farm_agent.models import CropPlan, FarmPolicy, LandPlan, SellingPlan


FULL_LAND_POLICY = FarmPolicy(
    crops=(
        CropPlan("MELON", 32, 80, 12, 17),
        CropPlan("WHEAT", 4, 10, 2, 26),
        CropPlan("TOMATO", 4, 50, 8, 18),
        CropPlan("STRAWBERRY", 4, 100, 10, 18),
    ),
    max_hands_per_day=10,
    minimum_cash_after_hire=500,
    last_hiring_day=28,
    selling=SellingPlan(minimum_price_ratio=0.0, liquidate_from_day=27),
    land=LandPlan(
        target_quadrants=4,
        minimum_cash_after_purchase=800,
        earliest_purchase_day=13,
        last_purchase_day=20,
    ),
    operating_cash_reserve=800,
    quadrant_scheduling=True,
    dynamic_crop_ranking=True,
)


def agent(obs):
    return agent_with_policy(obs, FULL_LAND_POLICY)
