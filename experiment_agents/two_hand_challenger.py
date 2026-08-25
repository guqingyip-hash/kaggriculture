"""K-005 challenger: promoted crop policy plus up to two hands per day."""

from main import FarmPolicy, ROBUST_W4_C2, agent_with_policy

TWO_HAND_POLICY = FarmPolicy(
    ROBUST_W4_C2.crops,
    max_hands_per_day=2,
    minimum_cash_after_hire=500,
    last_hiring_day=25,
)


def agent(obs):
    return agent_with_policy(obs, TWO_HAND_POLICY)
