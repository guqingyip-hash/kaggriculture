"""K-008 finalist: capital-efficient two-quadrant high-value portfolio."""

from farm_agent.controller import agent_with_policy
from farm_agent.models import CropPlan, FarmPolicy, LandPlan, SellingPlan


# Defined locally so the submission archive needs only this root file and the
# farm_agent package; experiment-only modules are deliberately not dependencies.
V4_POLICY = FarmPolicy(
    crops=(
        CropPlan("MELON", 16, 80, 12, 17),
        CropPlan("TOMATO", 8, 50, 8, 18),
        CropPlan("STRAWBERRY", 8, 100, 10, 18),
    ),
    max_hands_per_day=8,
    minimum_cash_after_hire=1200,
    last_hiring_day=28,
    selling=SellingPlan(0.0, 27, 80),
    land=LandPlan(2, 1500, 0, 18),
    operating_cash_reserve=1500,
)


def agent(obs):
    return agent_with_policy(obs, V4_POLICY)
