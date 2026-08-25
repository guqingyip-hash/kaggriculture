"""V6 challenger: V5 portfolio with workload-aware execution economics."""

from farm_agent.controller import agent_with_policy
from farm_agent.models import CropPlan, FarmPolicy, LandPlan, SellingPlan


V6_POLICY = FarmPolicy(
    crops=(
        CropPlan("MELON", 20, 80, 12, 17),
        CropPlan("TOMATO", 10, 50, 8, 18),
        CropPlan("STRAWBERRY", 10, 100, 10, 18),
    ),
    max_hands_per_day=8,
    minimum_cash_after_hire=1200,
    last_hiring_day=28,
    selling=SellingPlan(0.0, 27, 80),
    land=LandPlan(
        target_quadrants=2,
        minimum_cash_after_purchase=1500,
        earliest_purchase_day=0,
        last_purchase_day=18,
        minimum_productive_occupancy=0.70,
        seed_budget_after_purchase=400,
    ),
    operating_cash_reserve=1500,
    workload_based_hiring=True,
    productive_hours_per_unit=20,
)


def agent(obs):
    return agent_with_policy(obs, V6_POLICY)
