"""K-005 finalist: balanced eight plots and three hands through day 25."""

from main import BALANCED8_THREE_HANDS, agent_with_policy

BALANCED8_THREE_HANDS_POLICY = BALANCED8_THREE_HANDS


def agent(obs):
    return agent_with_policy(obs, BALANCED8_THREE_HANDS_POLICY)
