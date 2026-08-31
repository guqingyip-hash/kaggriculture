"""Versioned, independently searchable execution-layer parameters.

PolicyGenome expresses economic intent.  ExecutionGenome controls how a fixed
intent is scheduled.  Keeping the schemas separate prevents macro labels from
silently changing when the executor changes.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .models import ExecutionOptions


EXECUTION_SCHEMA_VERSION = "execution_v2"


@dataclass(frozen=True)
class ExecutionGenome:
    deadline_weight: float = 1.0
    travel_cost_weight: float = 4.0
    task_switch_penalty: float = 0.0
    persistent_task_bonus: float = 40.0
    transport_value_threshold: float = 0.0
    reservation_strength: float = 1.0
    day_end_feasibility_margin: int = 0
    chain_commitment_hours: int = 0


E2_EXECUTION_GENOME = ExecutionGenome()
E4_DEADLINE_FIRST = ExecutionGenome(
    deadline_weight=1.8,
    travel_cost_weight=3.5,
    task_switch_penalty=10.0,
    persistent_task_bonus=55.0,
    day_end_feasibility_margin=1,
    chain_commitment_hours=2,
)
E5_VALUE_GATED_CHAIN = ExecutionGenome(
    deadline_weight=1.2,
    travel_cost_weight=4.5,
    task_switch_penalty=18.0,
    persistent_task_bonus=65.0,
    transport_value_threshold=180.0,
    reservation_strength=1.0,
    day_end_feasibility_margin=1,
    chain_commitment_hours=4,
)
E6_RESERVATION_WORKLOAD = ExecutionGenome(
    deadline_weight=1.35,
    travel_cost_weight=5.5,
    task_switch_penalty=15.0,
    persistent_task_bonus=60.0,
    transport_value_threshold=120.0,
    reservation_strength=1.0,
    day_end_feasibility_margin=2,
    chain_commitment_hours=3,
)
E7_GUARDED_LATE_CHAIN = ExecutionGenome(
    deadline_weight=1.4,
    travel_cost_weight=4.0,
    task_switch_penalty=8.0,
    persistent_task_bonus=55.0,
    transport_value_threshold=120.0,
    reservation_strength=1.0,
    day_end_feasibility_margin=1,
    chain_commitment_hours=2,
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def repair_execution_genome(genome: ExecutionGenome) -> ExecutionGenome:
    """Return a legal scheduler configuration with bounded search ranges."""
    return ExecutionGenome(
        deadline_weight=_clamp(genome.deadline_weight, 0.0, 5.0),
        travel_cost_weight=_clamp(genome.travel_cost_weight, 0.0, 20.0),
        task_switch_penalty=_clamp(genome.task_switch_penalty, 0.0, 200.0),
        persistent_task_bonus=_clamp(genome.persistent_task_bonus, 0.0, 250.0),
        transport_value_threshold=_clamp(genome.transport_value_threshold, 0.0, 5000.0),
        reservation_strength=_clamp(genome.reservation_strength, 0.0, 1.0),
        day_end_feasibility_margin=int(_clamp(genome.day_end_feasibility_margin, 0, 6)),
        chain_commitment_hours=int(_clamp(genome.chain_commitment_hours, 0, 12)),
    )


def execution_options(genome: ExecutionGenome) -> ExecutionOptions:
    """Map every execution gene to a real scheduler control."""
    genome = repair_execution_genome(genome)
    return ExecutionOptions(
        feasible_deadlines=True,
        reserve_targets=genome.reservation_strength >= 0.5,
        transport_priority=True,
        transport_priority_from_day=0,
        value_gated_chains=True,
        deadline_weight=genome.deadline_weight,
        travel_cost_weight=genome.travel_cost_weight,
        task_switch_penalty=genome.task_switch_penalty,
        persistent_task_bonus=genome.persistent_task_bonus,
        transport_value_threshold=genome.transport_value_threshold,
        reservation_strength=genome.reservation_strength,
        day_end_feasibility_margin=genome.day_end_feasibility_margin,
        chain_commitment_hours=genome.chain_commitment_hours,
    )


def execution_genome_from_dict(data: dict) -> ExecutionGenome:
    expected = set(asdict(E2_EXECUTION_GENOME))
    if set(data) != expected:
        missing, extra = sorted(expected - set(data)), sorted(set(data) - expected)
        raise ValueError(f"ExecutionGenome schema mismatch; missing={missing}, extra={extra}")
    return repair_execution_genome(ExecutionGenome(**data))
