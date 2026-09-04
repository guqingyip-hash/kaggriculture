"""V4 execution genome with searchable chains, roles, batching and failure policy."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import math
import random
from typing import Any, Mapping

from .execution_genome import ExecutionGenome, ExecutionGenomeV3, repair_execution_genome


EXECUTION_V4_SCHEMA_VERSION = "execution_v4"
CHAIN_NAMES = (
    "CROP_CYCLE", "LIVESTOCK_SETUP", "LIVESTOCK_DAILY",
    "FERTILIZER_CYCLE", "CAPACITY_RECOVERY", "MARKET_RECOVERY", "LIQUIDATION",
)
TASK_KINDS = (
    "PLANT", "WATER", "HARVEST", "DELIVER_TO_SHED", "DIG",
    "BUILD_STRUCTURE", "PICKUP_ANIMAL", "PLACE_ANIMAL", "PICKUP_FEED",
    "FEED", "CARE", "ANIMAL_HARVEST", "COLLECT_FERTILIZER",
    "PICKUP_FERTILIZER", "FERTILIZE",
)
ROLE_NAMES = ("crop", "livestock", "logistics", "capacity", "flex")
QUADRANT_MODES = ("nearest", "fixed", "load_balanced")
FAILURE_POLICIES = ("release", "fallback", "retry_once")
IDLE_FALLBACK_MODES = ("pass", "nearest_positive", "capacity_recovery")


@dataclass(frozen=True)
class ExecutionGenomeV4:
    scheduler: ExecutionGenome = ExecutionGenome()
    chain_priority: tuple[float, ...] = (1.0,) * len(CHAIN_NAMES)
    task_kind_weight: tuple[float, ...] = (1.0,) * len(TASK_KINDS)
    worker_role_ratios: tuple[float, ...] = (0.3, 0.25, 0.2, 0.1, 0.15)
    quadrant_assignment_mode: str = "load_balanced"
    reservation_timeout: int = 12
    stall_timeout: int = 4
    interrupt_margin: float = 100.0
    transport_batch_size: int = 4
    transport_return_threshold: float = 100.0
    pickup_batch_size: int = 4
    feed_batch_size: int = 4
    fertilizer_batch_size: int = 2
    chain_failure_policy: str = "fallback"
    idle_fallback_mode: str = "nearest_positive"


def _finite(value: float) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("ExecutionGenomeV4 contains a non-finite number")
    return value


def _vector(values: tuple[float, ...], width: int, low: float, high: float, name: str) -> tuple[float, ...]:
    if len(values) != width:
        raise ValueError(f"{name} width must be {width}")
    return tuple(max(low, min(high, _finite(value))) for value in values)


def repair_execution_genome_v4(genome: ExecutionGenomeV4) -> ExecutionGenomeV4:
    if genome.quadrant_assignment_mode not in QUADRANT_MODES:
        raise ValueError("unknown quadrant assignment mode")
    if genome.chain_failure_policy not in FAILURE_POLICIES:
        raise ValueError("unknown chain failure policy")
    if genome.idle_fallback_mode not in IDLE_FALLBACK_MODES:
        raise ValueError("unknown idle fallback mode")
    ratios = _vector(genome.worker_role_ratios, len(ROLE_NAMES), 0.0, 1.0, "worker_role_ratios")
    total = sum(ratios)
    ratios = ((0.0, 0.0, 0.0, 0.0, 1.0) if total <= 0 else tuple(value / total for value in ratios))
    return replace(
        genome,
        scheduler=repair_execution_genome(genome.scheduler),
        chain_priority=_vector(genome.chain_priority, len(CHAIN_NAMES), 0.0, 5.0, "chain_priority"),
        task_kind_weight=_vector(genome.task_kind_weight, len(TASK_KINDS), 0.0, 5.0, "task_kind_weight"),
        worker_role_ratios=ratios,
        reservation_timeout=int(max(1, min(168, genome.reservation_timeout))),
        stall_timeout=int(max(1, min(48, genome.stall_timeout))),
        interrupt_margin=max(0.0, min(10_000.0, _finite(genome.interrupt_margin))),
        transport_batch_size=int(max(1, min(100, genome.transport_batch_size))),
        transport_return_threshold=max(0.0, min(20_000.0, _finite(genome.transport_return_threshold))),
        pickup_batch_size=int(max(1, min(100, genome.pickup_batch_size))),
        feed_batch_size=int(max(1, min(100, genome.feed_batch_size))),
        fertilizer_batch_size=int(max(1, min(100, genome.fertilizer_batch_size))),
    )


def chain_priority_map(genome: ExecutionGenomeV4) -> dict[str, float]:
    genome = repair_execution_genome_v4(genome)
    return dict(zip(CHAIN_NAMES, genome.chain_priority))


def task_weight_map(genome: ExecutionGenomeV4) -> dict[str, float]:
    genome = repair_execution_genome_v4(genome)
    return dict(zip(TASK_KINDS, genome.task_kind_weight))


ROLE_TASKS = {
    "crop": {"PLANT", "WATER", "HARVEST", "FERTILIZE"},
    "livestock": {"BUILD_STRUCTURE", "PICKUP_ANIMAL", "PLACE_ANIMAL", "PICKUP_FEED", "FEED", "CARE", "ANIMAL_HARVEST", "COLLECT_FERTILIZER"},
    "logistics": {"DELIVER_TO_SHED", "PICKUP_ANIMAL", "PICKUP_FEED", "PICKUP_FERTILIZER", "HARVEST", "ANIMAL_HARVEST"},
    "capacity": {"DIG", "BUILD_STRUCTURE"},
    "flex": set(TASK_KINDS),
}


def role_assignments(genome: ExecutionGenomeV4, unit_count: int) -> tuple[str, ...]:
    genome = repair_execution_genome_v4(genome)
    if unit_count <= 0:
        return ()
    raw = [ratio * unit_count for ratio in genome.worker_role_ratios]
    counts = [int(value) for value in raw]
    for index in sorted(range(len(raw)), key=lambda i: raw[i] - counts[i], reverse=True)[:unit_count - sum(counts)]:
        counts[index] += 1
    result = [role for role, count in zip(ROLE_NAMES, counts) for _ in range(count)]
    return tuple(result[:unit_count])


def role_task_multipliers(genome: ExecutionGenomeV4, unit_count: int) -> dict[int, dict[str, float]]:
    result = {}
    for unit, role in enumerate(role_assignments(genome, unit_count)):
        preferred = ROLE_TASKS[role]
        result[unit] = {kind: (1.35 if kind in preferred else 0.72) for kind in TASK_KINDS}
    return result


def migrate_v3_execution_to_v4(source: ExecutionGenomeV3) -> ExecutionGenomeV4:
    roles = {
        "generalist": (0.0, 0.0, 0.0, 0.0, 1.0),
        "crop_livestock_split": (0.6, 0.4, 0.0, 0.0, 0.0),
        "logistics_reserve": (0.35, 0.25, 0.25, 0.0, 0.15),
    }[source.worker_role_mode]
    chain = [1.0] * len(CHAIN_NAMES)
    if source.chain_mode == "crop_finish":
        chain[0], chain[5] = 1.35, 1.2
    elif source.chain_mode == "livestock_cycle":
        chain[1], chain[2] = 1.3, 1.45
    elif source.chain_mode == "capacity_recovery":
        chain[4], chain[5] = 1.4, 1.25
    return repair_execution_genome_v4(ExecutionGenomeV4(
        scheduler=source.scheduler, chain_priority=tuple(chain), worker_role_ratios=roles,
        transport_return_threshold=source.scheduler.transport_value_threshold,
        chain_failure_policy="fallback" if source.interrupt_policy != "finish_chain" else "retry_once",
    ))


BASELINE_EXECUTION_GENOME_V4 = repair_execution_genome_v4(ExecutionGenomeV4())


def execution_genome_v4_from_dict(data: Mapping[str, Any]) -> ExecutionGenomeV4:
    expected = set(asdict(BASELINE_EXECUTION_GENOME_V4))
    if set(data) != expected:
        raise ValueError(f"ExecutionGenomeV4 schema mismatch; missing={sorted(expected-set(data))}, extra={sorted(set(data)-expected)}")
    values = dict(data)
    values["scheduler"] = ExecutionGenome(**values["scheduler"])
    for key in ("chain_priority", "task_kind_weight", "worker_role_ratios"):
        values[key] = tuple(values[key])
    return repair_execution_genome_v4(ExecutionGenomeV4(**values))


def random_execution_genome_v4(rng: random.Random) -> ExecutionGenomeV4:
    scheduler = ExecutionGenome(
        deadline_weight=rng.uniform(0.3, 3.0), travel_cost_weight=rng.uniform(1, 12),
        task_switch_penalty=rng.uniform(0, 80), persistent_task_bonus=rng.uniform(0, 120),
        transport_value_threshold=rng.uniform(0, 600), reservation_strength=rng.random(),
        day_end_feasibility_margin=rng.randint(0, 4), chain_commitment_hours=rng.randint(0, 12),
    )
    return repair_execution_genome_v4(ExecutionGenomeV4(
        scheduler=scheduler,
        chain_priority=tuple(rng.uniform(0.4, 1.8) for _ in CHAIN_NAMES),
        task_kind_weight=tuple(rng.uniform(0.5, 1.6) for _ in TASK_KINDS),
        worker_role_ratios=tuple(rng.random() for _ in ROLE_NAMES),
        quadrant_assignment_mode=rng.choice(QUADRANT_MODES), reservation_timeout=rng.randint(4, 36),
        stall_timeout=rng.randint(2, 12), interrupt_margin=rng.uniform(0, 500),
        transport_batch_size=rng.randint(1, 12), transport_return_threshold=rng.uniform(0, 800),
        pickup_batch_size=rng.randint(1, 12), feed_batch_size=rng.randint(1, 12),
        fertilizer_batch_size=rng.randint(1, 6), chain_failure_policy=rng.choice(FAILURE_POLICIES),
        idle_fallback_mode=rng.choice(IDLE_FALLBACK_MODES),
    ))


def mutate_execution_genome_v4(genome: ExecutionGenomeV4, rng: random.Random, rate: float = 0.2) -> ExecutionGenomeV4:
    genome = repair_execution_genome_v4(genome)
    values = asdict(genome)
    for key in ("chain_priority", "task_kind_weight", "worker_role_ratios"):
        values[key] = [value + rng.uniform(-0.25, 0.25) if rng.random() < rate else value for value in values[key]]
    for key, step in {
        "reservation_timeout": 3, "stall_timeout": 1, "interrupt_margin": 50,
        "transport_batch_size": 1, "transport_return_threshold": 50,
        "pickup_batch_size": 1, "feed_batch_size": 1, "fertilizer_batch_size": 1,
    }.items():
        if rng.random() < rate:
            values[key] += rng.choice((-step, step))
    if rng.random() < rate:
        values["quadrant_assignment_mode"] = rng.choice(QUADRANT_MODES)
    if rng.random() < rate:
        values["chain_failure_policy"] = rng.choice(FAILURE_POLICIES)
    if rng.random() < rate:
        values["idle_fallback_mode"] = rng.choice(IDLE_FALLBACK_MODES)
    values["scheduler"] = ExecutionGenome(**values["scheduler"])
    values["chain_priority"] = tuple(values["chain_priority"])
    values["task_kind_weight"] = tuple(values["task_kind_weight"])
    values["worker_role_ratios"] = tuple(values["worker_role_ratios"])
    return repair_execution_genome_v4(ExecutionGenomeV4(**values))


def crossover_execution_genome_v4(first: ExecutionGenomeV4, second: ExecutionGenomeV4, rng: random.Random) -> ExecutionGenomeV4:
    first, second = repair_execution_genome_v4(first), repair_execution_genome_v4(second)
    left, right = asdict(first), asdict(second)
    scheduler = {
        key: (value if rng.random() < 0.5 else right["scheduler"][key])
        for key, value in left["scheduler"].items()
    }
    values: dict[str, Any] = {"scheduler": ExecutionGenome(**scheduler)}
    for key in left:
        if key == "scheduler":
            continue
        a, b = left[key], right[key]
        if isinstance(a, (list, tuple)):
            values[key] = tuple(x if rng.random() < 0.5 else y for x, y in zip(a, b))
        else:
            values[key] = a if rng.random() < 0.5 else b
    return repair_execution_genome_v4(ExecutionGenomeV4(**values))
