"""K-005 finalist: fast eight-plot rotation and two hands through day 25."""

from main import CropPlan, FarmPolicy, agent_with_policy

FAST8_TWO_HANDS_POLICY = FarmPolicy(
    (
        CropPlan("CARROT", 4, 20, 3, 26),
        CropPlan("WHEAT", 4, 10, 2, 24),
    ),
    max_hands_per_day=2,
    minimum_cash_after_hire=500,
    last_hiring_day=25,
)


def agent(obs):
    return agent_with_policy(obs, FAST8_TWO_HANDS_POLICY)

