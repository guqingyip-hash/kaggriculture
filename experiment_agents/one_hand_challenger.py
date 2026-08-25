"""K-005 challenger: promoted crop policy plus one hand per useful day."""

from main import FarmPolicy, ROBUST_W4_C2, agent_with_policy

ONE_HAND_POLICY = FarmPolicy(
    ROBUST_W4_C2.crops,
    max_hands_per_day=1,
    minimum_cash_after_hire=500,
    last_hiring_day=25,
)


def agent(obs):
    return agent_with_policy(obs, ONE_HAND_POLICY)
