"""Stable, pluggable execution profiles for policy-search experiments.

Profiles share the existing tested planner and action contract.  They change
only documented scheduling capabilities, so a policy can be evaluated under
different executors without rewriting its economic intent.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Protocol

from .models import Action, ExecutionOptions, FarmPolicy
from .execution_genome import (
    E4_DEADLINE_FIRST,
    E5_VALUE_GATED_CHAIN,
    E6_RESERVATION_WORKLOAD,
    E7_GUARDED_LATE_CHAIN,
    ExecutionGenome,
    ExecutionGenomeV3,
    execution_options,
    execution_options_v3,
)
from .planning import assign_unit_actions
from .state import AgentState


class ExecutionPlugin(Protocol):
    """Contract implemented by every interchangeable executor."""

    profile_id: str
    version: str

    def prepare_policy(self, policy: FarmPolicy) -> FarmPolicy: ...

    def assign_unit_actions(
        self, *, state: AgentState, policy: FarmPolicy, memory: object,
    ) -> list[Action]: ...


class SchedulingProfile:
    """A conservative plugin backed by the established task allocator."""

    def __init__(
        self, profile_id: str, *, global_tasks: bool, deadlines: bool,
        reservations: bool, transport: bool, value_chains: bool,
        transport_from_day: int | None, quadrants: bool, workload_hiring: bool,
    ) -> None:
        self.profile_id = profile_id
        self.version = "execution-plugin-v1"
        self._global_tasks = global_tasks
        self._execution = ExecutionOptions(
            feasible_deadlines=deadlines,
            reserve_targets=reservations,
            transport_priority=transport,
            transport_priority_from_day=transport_from_day,
            value_gated_chains=value_chains,
        )
        self._quadrants = quadrants
        self._workload_hiring = workload_hiring

    def prepare_policy(self, policy: FarmPolicy) -> FarmPolicy:
        # A V2 genome may tune the day from which transport becomes urgent.
        # Profiles that do not support transport deliberately ignore it.
        transport_from_day = (
            policy.execution.transport_priority_from_day
            if self._execution.transport_priority
            else None
        )
        return replace(
            policy,
            global_task_scheduling=self._global_tasks,
            execution=replace(
                self._execution,
                transport_priority_from_day=transport_from_day,
            ),
            quadrant_scheduling=self._quadrants,
            workload_based_hiring=self._workload_hiring,
        )

    def assign_unit_actions(
        self, *, state: AgentState, policy: FarmPolicy, memory: object,
    ) -> list[Action]:
        actions = assign_unit_actions(
            tiles=state.tiles, positions=state.positions,
            inventories=state.inventories, seeds=state.seeds, shed=state.shed,
            day=state.day, policy=policy, prices=state.market_prices,
            hour=state.hour, task_queue=getattr(memory, "task_queue"),
            execution=policy.execution,
        )
        trace = getattr(memory, "execution_trace", None)
        if trace is not None:
            trace.record_scheduler_decision(
                state=state,
                policy=policy,
                queue=getattr(memory, "task_queue"),
                actions=actions,
                stage_name=getattr(memory, "compiled_stage_name", "unknown"),
            )
        return actions


class GenomeExecutionProfile(SchedulingProfile):
    """A scheduler whose numeric behaviour is supplied by ExecutionGenome."""

    def __init__(
        self,
        profile_id: str,
        genome: ExecutionGenome,
        *,
        quadrants: bool = False,
        workload_hiring: bool = False,
    ) -> None:
        super().__init__(
            profile_id,
            global_tasks=True,
            deadlines=True,
            reservations=True,
            transport=True,
            value_chains=True,
            transport_from_day=0,
            quadrants=quadrants,
            workload_hiring=workload_hiring,
        )
        self.version = "execution-plugin-v2"
        self.genome = genome
        self._execution = execution_options(genome)


class V3GenomeExecutionProfile(SchedulingProfile):
    """A custom profile whose mixed execution genome is fully auditable."""

    def __init__(self, profile_id: str, genome: ExecutionGenomeV3) -> None:
        super().__init__(
            profile_id,
            global_tasks=True,
            deadlines=True,
            reservations=True,
            transport=True,
            value_chains=True,
            transport_from_day=0,
            quadrants=False,
            workload_hiring=False,
        )
        self.version = "execution-plugin-v3-mixed-genome"
        self.genome = genome
        self._execution = execution_options_v3(genome)


class PhaseGatedGenomeExecutionProfile(SchedulingProfile):
    """Retain the established executor early, then enable a bounded late profile."""

    def __init__(self, profile_id: str, genome: ExecutionGenome, *, activation_day: int) -> None:
        super().__init__(
            profile_id,
            global_tasks=True,
            deadlines=True,
            reservations=True,
            transport=True,
            value_chains=True,
            transport_from_day=18,
            quadrants=False,
            workload_hiring=False,
        )
        self.version = "execution-plugin-v3-phase-gated"
        self.genome = genome
        self.activation_day = int(activation_day)
        self._late_execution = execution_options(genome)

    def execution_for_day(self, policy: FarmPolicy, day: int) -> ExecutionOptions:
        return policy.execution if day < self.activation_day else self._late_execution

    def assign_unit_actions(
        self, *, state: AgentState, policy: FarmPolicy, memory: object,
    ) -> list[Action]:
        execution = self.execution_for_day(policy, state.day)
        actions = assign_unit_actions(
            tiles=state.tiles, positions=state.positions,
            inventories=state.inventories, seeds=state.seeds, shed=state.shed,
            day=state.day, policy=policy, prices=state.market_prices,
            hour=state.hour, task_queue=getattr(memory, "task_queue"),
            execution=execution,
        )
        trace = getattr(memory, "execution_trace", None)
        if trace is not None:
            traced_policy = replace(policy, execution=execution)
            trace.record_scheduler_decision(
                state=state, policy=traced_policy,
                queue=getattr(memory, "task_queue"), actions=actions,
                stage_name=getattr(memory, "compiled_stage_name", "unknown"),
            )
        return actions


EXECUTION_PROFILES: dict[str, ExecutionPlugin] = {
    "E0_local": SchedulingProfile(
        "E0_local", global_tasks=False, deadlines=False, reservations=False,
        transport=False, value_chains=False, transport_from_day=None,
        quadrants=False, workload_hiring=False,
    ),
    "E1_deadline_reservation": SchedulingProfile(
        "E1_deadline_reservation", global_tasks=True, deadlines=True,
        reservations=True, transport=False, value_chains=False,
        transport_from_day=None, quadrants=False, workload_hiring=False,
    ),
    "E2_transport_chain": SchedulingProfile(
        "E2_transport_chain", global_tasks=True, deadlines=True,
        reservations=True, transport=True, value_chains=True,
        transport_from_day=18, quadrants=False, workload_hiring=False,
    ),
    "E3_quadrant_workload": SchedulingProfile(
        "E3_quadrant_workload", global_tasks=True, deadlines=True,
        reservations=True, transport=True, value_chains=True,
        transport_from_day=18, quadrants=True, workload_hiring=True,
    ),
    "E4_deadline_first": GenomeExecutionProfile(
        "E4_deadline_first", E4_DEADLINE_FIRST,
    ),
    "E5_value_gated_chain": GenomeExecutionProfile(
        "E5_value_gated_chain", E5_VALUE_GATED_CHAIN,
    ),
    "E6_reservation_workload": GenomeExecutionProfile(
        "E6_reservation_workload", E6_RESERVATION_WORKLOAD,
        quadrants=True, workload_hiring=True,
    ),
    "E7_guarded_late_chain": PhaseGatedGenomeExecutionProfile(
        "E7_guarded_late_chain", E7_GUARDED_LATE_CHAIN,
        activation_day=15,
    ),
}


def get_execution_profile(profile_id: str) -> ExecutionPlugin:
    try:
        return EXECUTION_PROFILES[profile_id]
    except KeyError as exc:
        raise ValueError(f"unknown execution profile: {profile_id}") from exc


def execution_profile_from_genome(
    genome: ExecutionGenome, *, profile_id: str = "E_custom",
) -> ExecutionPlugin:
    """Create an unregistered profile for controlled EA evaluation."""
    return GenomeExecutionProfile(profile_id, genome)


def execution_profile_from_genome_v3(
    genome: ExecutionGenomeV3, *, profile_id: str = "E_v3_custom",
) -> ExecutionPlugin:
    """Create an unregistered mixed execution plugin for EA evaluation."""
    return V3GenomeExecutionProfile(profile_id, genome)
