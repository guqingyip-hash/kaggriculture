"""Closed-loop livestock annuity challenger (8C6S blueprint).

The herd spec is rebuilt from the live observation every call, so the
Town-conditional herd re-selection (YARN_STORE → sheep-heavy, milk shops →
cow-heavy) stays reactive instead of being frozen at game start.

Known follow-up: the global task scheduler is intentionally not enabled —
it has no animal tasks, and the per-unit cascade already gives animal work
top priority.
"""

from farm_agent.controller import agent_with_policy
from farm_agent.state import AgentState
from farm_agent.strategy import livestock_annuity_policy

POLICY_NAME = "livestock_annuity_v1"


def agent(obs):
    state = AgentState.from_observation(obs)
    policy = livestock_annuity_policy(state.unlocked_shops)
    return agent_with_policy(obs, policy)
