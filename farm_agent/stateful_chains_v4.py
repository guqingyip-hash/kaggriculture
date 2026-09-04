"""Stateful V4 chain coordinator implementing the ExecutionPlugin contract."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from .execution_genome import execution_options
from .execution_genome_v4 import (
    ExecutionGenomeV4, chain_priority_map, repair_execution_genome_v4,
    role_task_multipliers, task_weight_map,
)
from .models import Action, FarmPolicy
from .planning import assign_unit_actions
from .state import AgentState


@dataclass
class ChainInstance:
    chain_id: str
    unit: int
    started_step: int
    last_progress_step: int
    task_id: str = ""
    retries: int = 0


@dataclass
class StatefulChainMemory:
    instances: dict[int, ChainInstance] = field(default_factory=dict)


class StatefulExecutionProfileV4:
    version = "execution-plugin-v4-stateful-chains-v1"

    def __init__(self, genome: ExecutionGenomeV4, *, profile_id: str = "E_v4_stateful_chains") -> None:
        self.profile_id = profile_id
        self.genome = repair_execution_genome_v4(genome)

    def prepare_policy(self, policy: FarmPolicy) -> FarmPolicy:
        options = execution_options(self.genome.scheduler)
        options = replace(
            options,
            transport_priority=True,
            transport_value_threshold=max(
                self.genome.transport_return_threshold,
                policy.execution.transport_value_threshold,
            ),
            task_priority_multipliers=tuple(sorted(task_weight_map(self.genome).items())),
            worker_role_mode="generalist",
        )
        return replace(
            policy, global_task_scheduling=True, quadrant_scheduling=(self.genome.quadrant_assignment_mode != "nearest"),
            execution=options,
        )

    def _memory(self, memory: Any) -> StatefulChainMemory:
        value = getattr(memory, "v4_execution_memory", None)
        if not isinstance(value, StatefulChainMemory):
            value = StatefulChainMemory()
            memory.v4_execution_memory = value
        return value

    def _preferences(self, state: AgentState, chain_memory: StatefulChainMemory) -> dict[int, str]:
        step = state.day * 24 + state.hour
        result = {}
        for unit, instance in list(chain_memory.instances.items()):
            age = step - instance.started_step
            stalled = step - instance.last_progress_step
            if age > self.genome.reservation_timeout or stalled > self.genome.stall_timeout:
                if self.genome.chain_failure_policy == "retry_once" and instance.retries == 0:
                    instance.retries += 1
                    instance.started_step = step
                    instance.last_progress_step = step
                else:
                    del chain_memory.instances[unit]
                    if self.genome.chain_failure_policy == "fallback":
                        result[unit] = "CAPACITY_RECOVERY"
                    continue
            result[unit] = instance.chain_id
        return result

    def assign_unit_actions(self, *, state: AgentState, policy: FarmPolicy, memory: Any) -> list[Action]:
        chain_memory = self._memory(memory)
        preferences = self._preferences(state, chain_memory)
        allowed = set(getattr(memory, "v4_allowed_task_kinds", ()) or ()) or None
        task_weights = task_weight_map(self.genome)
        if self.genome.idle_fallback_mode == "capacity_recovery":
            task_weights["DIG"] *= 2.0
        actions = assign_unit_actions(
            tiles=state.tiles, positions=state.positions, inventories=state.inventories,
            seeds=state.seeds, shed=state.shed, day=state.day, hour=state.hour,
            policy=policy, prices=state.market_prices, task_queue=memory.task_queue,
            execution=replace(policy.execution, task_priority_multipliers=tuple(sorted(task_weights.items()))),
            allowed_task_kinds=allowed,
            chain_priority_multipliers=chain_priority_map(self.genome),
            unit_chain_preferences=preferences,
            unit_task_multipliers_override=role_task_multipliers(self.genome, len(state.positions)),
            interrupt_margin=self.genome.interrupt_margin,
            fallback_to_local=self.genome.idle_fallback_mode == "nearest_positive",
            task_generation_options={
                "transport_batch_size": self.genome.transport_batch_size,
                "pickup_batch_size": self.genome.pickup_batch_size,
                "feed_batch_size": self.genome.feed_batch_size,
                "fertilizer_batch_size": self.genome.fertilizer_batch_size,
            },
            quadrant_assignment_mode=self.genome.quadrant_assignment_mode,
        )
        step = state.day * 24 + state.hour
        for unit, task_id in memory.task_queue.assignments.items():
            task = memory.task_queue.tasks.get(task_id)
            if task is None or not task.chain_id:
                continue
            previous = chain_memory.instances.get(unit)
            if previous is None or previous.chain_id != task.chain_id:
                chain_memory.instances[unit] = ChainInstance(task.chain_id, unit, step, step, task.task_id)
            elif previous.task_id != task.task_id:
                previous.task_id = task.task_id
                previous.last_progress_step = step
        trace = getattr(memory, "execution_trace", None)
        if trace is not None:
            trace.record_scheduler_decision(
                state=state, policy=policy, queue=memory.task_queue, actions=actions,
                stage_name=getattr(memory, "compiled_stage_name", "unknown"),
            )
        return actions


def execution_profile_from_genome_v4(
    genome: ExecutionGenomeV4, *, profile_id: str = "E_v4_stateful_chains",
) -> StatefulExecutionProfileV4:
    return StatefulExecutionProfileV4(genome, profile_id=profile_id)
