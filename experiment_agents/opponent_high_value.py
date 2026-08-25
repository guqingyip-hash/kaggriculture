from farm_agent.controller import agent_with_policy
from experiment_agents.competitive_policies import HIGH_VALUE_LAND2


def agent(obs):
    return agent_with_policy(obs, HIGH_VALUE_LAND2)
