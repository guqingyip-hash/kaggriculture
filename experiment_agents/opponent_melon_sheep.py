from farm_agent.controller import agent_with_policy
from experiment_agents.competitive_policies import MELON_SHEEP


def agent(obs):
    return agent_with_policy(obs, MELON_SHEEP)
