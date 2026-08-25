"""V5 economics with the persistent global task scheduler enabled."""

from dataclasses import replace

from farm_agent.controller import agent_with_policy
from farm_agent.models import ECONOMIC_V5

POLICY_NAME = "ECONOMIC_V5_GLOBAL_TASKS"
POLICY = replace(
    ECONOMIC_V5,
    global_task_scheduling=True,
    persistent_task_bonus=40.0,
)


def agent(obs):
    return agent_with_policy(obs, POLICY)
