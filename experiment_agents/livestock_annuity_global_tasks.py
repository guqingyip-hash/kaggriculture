"""Kimi livestock blueprint with global animal-task scheduling enabled.

This is an experiment, not a production candidate.  It tests whether the
existing multi-species economy becomes viable when animal service work enters
the same queue as crop work.
"""

from dataclasses import replace

from farm_agent.controller import agent_with_policy
from farm_agent.models import DEADLINE_RESERVATION_EXECUTION
from farm_agent.state import AgentState
from farm_agent.strategy import livestock_annuity_policy


POLICY_NAME = "K014_LIVESTOCK_ANNUITY_GLOBAL_TASKS"


def agent(obs):
    state = AgentState.from_observation(obs)
    policy = livestock_annuity_policy(state.unlocked_shops)
    policy = replace(
        policy,
        global_task_scheduling=True,
        execution=DEADLINE_RESERVATION_EXECUTION,
    )
    return agent_with_policy(obs, policy)
