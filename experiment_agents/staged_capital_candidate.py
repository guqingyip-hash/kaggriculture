"""Experimental candidate: staged capital controller, never the production entry."""

from farm_agent.capital_controller import decide_capital_phase
from farm_agent.controller import act_with_policy
from farm_agent.memory import memory_for_player
from farm_agent.state import AgentState


POLICY_NAME = "K013_STAGED_CAPITAL_V1"


def agent(obs):
    state = AgentState.from_observation(obs)
    memory = memory_for_player(state.player)
    memory.observe(obs)
    decision = decide_capital_phase(state, memory)
    action = act_with_policy(obs, state, decision.policy)
    memory.record_submission(action)
    return action
