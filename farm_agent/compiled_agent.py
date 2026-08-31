"""Episode agent factory for one compiled strategy and one fixed executor."""

from __future__ import annotations

from typing import Any, Callable

from .controller import act_with_policy
from .execution_profiles import get_execution_profile
from .execution_trace import ExecutionTrace
from .memory import memory_for_player
from .state import AgentState
from .strategy_compiler import CompiledStrategy


def compiled_strategy_agent(
    strategy: CompiledStrategy,
    *,
    execution_trace: ExecutionTrace | None = None,
    executor_override: object | None = None,
) -> Callable[[dict[str, Any]], dict[str, list[Any]]]:
    """Return an agent that never changes high-level route inside an episode."""
    executor = executor_override or get_execution_profile(strategy.executor_id)

    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        state = AgentState.from_observation(obs)
        memory = memory_for_player(state.player)
        memory.observe(obs)
        stage = strategy.decide(
            state,
            prior_stage_index=memory.compiled_phase_index,
        )
        memory.compiled_phase_index = strategy.phase_index(stage)
        memory.execution_trace = execution_trace
        memory.compiled_stage_name = stage.name
        action = act_with_policy(obs, state, stage.policy, executor)
        memory.record_submission(action)
        return action

    return agent
