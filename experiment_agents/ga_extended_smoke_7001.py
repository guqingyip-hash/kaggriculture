"""Frozen extended-genome smoke finalist; not a promoted policy."""

from farm_agent.controller import agent_with_policy
from farm_agent.models import (AnimalPlan, CropPlan, FarmPolicy,
                               FertilizerPlan, SellingPlan)

GA_EXTENDED_SMOKE_7001_POLICY = FarmPolicy(
    crops=(
        CropPlan("WHEAT", 4, 10, 2, 26),
        CropPlan("CARROT", 4, 20, 3, 25),
    ),
    max_hands_per_day=3,
    minimum_cash_after_hire=500,
    last_hiring_day=27,
    selling=SellingPlan(
        minimum_price_ratio=0.0,
        liquidate_from_day=27,
        shed_pressure_limit=80,
    ),
    fertilizer=FertilizerPlan(enabled=False),
    animal=AnimalPlan(
        target_count=1,
        last_purchase_day=18,
        care=True,
        collect_fertilizer=True,
    ),
)


def agent(obs):
    return agent_with_policy(obs, GA_EXTENDED_SMOKE_7001_POLICY)
