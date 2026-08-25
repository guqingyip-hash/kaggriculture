"""Modern opponent: continuously execute the market-scarcity candidate."""

from dataclasses import replace

from farm_agent.controller import act_with_policy
from farm_agent.memory import memory_for_player
from farm_agent.state import AgentState
from farm_agent.strategy import generate_candidate_plans


def agent(obs):
    state = AgentState.from_observation(obs)
    memory = memory_for_player(state.player)
    memory.observe(obs)
    opponent = memory.opponent_snapshot.crops if memory.opponent_snapshot else {}
    candidates = generate_candidate_plans(state, opponent_crops=opponent)
    selected = next(plan for plan in candidates if plan.name == "market_scarcity")
    policy = replace(selected.policy, global_task_scheduling=True)
    action = act_with_policy(obs, state, policy)
    memory.record_submission(action)
    return action
