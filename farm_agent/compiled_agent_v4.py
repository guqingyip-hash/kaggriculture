"""Episode agent factory for one V4 macro program and V4 execution genome."""

from __future__ import annotations

from typing import Any, Callable

from .controller import act_with_policy
from .execution_genome_v4 import ExecutionGenomeV4
from .memory import memory_for_player
from .state import AgentState
from .stateful_chains_v4 import execution_profile_from_genome_v4
from .strategy_compiler_v4 import CompiledStrategyV4, StrategyMemoryV4
from .execution_trace import ExecutionTrace


def compiled_strategy_agent_v4(
    strategy: CompiledStrategyV4, execution: ExecutionGenomeV4,
    *, execution_trace: ExecutionTrace | None = None,
) -> Callable[[dict[str, Any]], dict[str, list[Any]]]:
    executor = execution_profile_from_genome_v4(execution)

    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        state = AgentState.from_observation(obs)
        memory = memory_for_player(state.player)
        memory.observe(obs)
        if not isinstance(memory.v4_strategy_memory, StrategyMemoryV4):
            memory.v4_strategy_memory = StrategyMemoryV4()
        opponent = memory.opponent_snapshot
        opponent_features = {
            "crops": dict(opponent.crops), "animals": dict(opponent.animals),
        } if opponent is not None else None
        stage = strategy.decide(state, memory.v4_strategy_memory, opponent=opponent_features)
        memory.compiled_phase_index = stage.stage_index
        memory.compiled_stage_name = stage.name
        memory.v4_allowed_task_kinds = stage.allowed_task_kinds
        memory.execution_trace = execution_trace
        action = act_with_policy(obs, state, stage.policy, executor)
        memory.record_submission(action)
        return action

    return agent
