"""Versioned, independently searchable execution-layer parameters.

PolicyGenome expresses economic intent.  ExecutionGenome controls how a fixed
intent is scheduled.  Keeping the schemas separate prevents macro labels from
silently changing when the executor changes.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import random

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


# The first V3 batch turns task-chain choice and worker organisation into
# searchable discrete variables.  These modes modify task utility only; they
# never bypass the validated task queue or emit actions directly.
CHAIN_MODES = (
    "balanced",
    "crop_finish",
    "livestock_cycle",
    "capacity_recovery",
)
WORKER_ROLE_MODES = (
    "generalist",
    "crop_livestock_split",
    "logistics_reserve",
)
INTERRUPT_POLICIES = (
    "legacy",
    "flexible",
    "deadline_guarded",
    "finish_chain",
)
TRANSPORT_CHAIN_MODES = (
    "legacy_day_gate",
    "return_immediately",
    "value_gated",
)


@dataclass(frozen=True)
class ExecutionGenomeV3:
    """Mixed execution genome for dedicated execution-only EA cycles.

    ``scheduler`` is the existing numeric V2 genome.  The remaining four
    genes select real task-chain and allocation behaviours implemented by the
    tested global scheduler.
    """

    scheduler: ExecutionGenome = ExecutionGenome()
    chain_mode: str = "balanced"
    worker_role_mode: str = "generalist"
    interrupt_policy: str = "legacy"
    transport_chain_mode: str = "legacy_day_gate"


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
        reserve_targets=genome.reservation_strength > 0.0,
        transport_priority=True,
        transport_priority_from_day=0,
        value_gated_chains=True,
        deadline_weight=genome.deadline_weight,
        travel_cost_weight=genome.travel_cost_weight,
        task_switch_penalty=genome.task_switch_penalty,
        persistent_task_bonus=genome.persistent_task_bonus,
        transport_value_threshold=genome.transport_value_threshold,
        reservation_strength=genome.reservation_strength,
        reservation_retention_bonus=50.0 * genome.reservation_strength,
        day_end_feasibility_margin=genome.day_end_feasibility_margin,
        chain_commitment_hours=genome.chain_commitment_hours,
    )


def chain_task_multipliers(mode: str) -> dict[str, float]:
    """Return the task-level macro selected by one discrete chain gene."""
    profiles = {
        "balanced": {},
        "crop_finish": {
            "WATER": 1.35, "HARVEST": 1.30, "PLANT": 1.12,
            "DELIVER_TO_SHED": 1.18,
            "FEED": 0.90, "CARE": 0.90, "ANIMAL_HARVEST": 0.92,
        },
        "livestock_cycle": {
            "FEED": 1.45, "CARE": 1.25, "ANIMAL_HARVEST": 1.25,
            "COLLECT_FERTILIZER": 1.15, "WATER": 0.92,
            "HARVEST": 0.92, "PLANT": 0.90,
            "PICKUP_ANIMAL": 1.30, "PLACE_ANIMAL": 1.35,
            "BUILD_STRUCTURE": 1.25, "PICKUP_FEED": 1.35,
        },
        "capacity_recovery": {
            "DIG": 1.40, "HARVEST": 1.30, "ANIMAL_HARVEST": 1.22,
            "WATER": 1.12, "PLANT": 1.10, "DELIVER_TO_SHED": 1.25,
        },
    }
    try:
        return dict(profiles[mode])
    except KeyError as error:
        raise ValueError(f"unknown execution chain mode: {mode}") from error


def worker_task_multipliers(mode: str, unit_count: int) -> dict[int, dict[str, float]]:
    """Create deterministic role biases for the actual global matcher."""
    if mode not in WORKER_ROLE_MODES:
        raise ValueError(f"unknown worker role mode: {mode}")
    if unit_count <= 1 or mode == "generalist":
        return {}
    crop = ("WATER", "HARVEST", "PLANT", "DIG")
    livestock = ("FEED", "CARE", "ANIMAL_HARVEST", "COLLECT_FERTILIZER")
    if mode == "crop_livestock_split":
        # A split mode with two workers must still create two roles.  Cap the
        # crop group at ``unit_count - 1`` so livestock never loses every
        # worker merely because rounding favours the larger crop group.
        crop_count = min(unit_count - 1, max(1, (unit_count * 2 + 2) // 3))
        result: dict[int, dict[str, float]] = {}
        for unit in range(unit_count):
            preferred = crop if unit < crop_count else livestock
            secondary = livestock if unit < crop_count else crop
            result[unit] = {
                **{kind: 1.25 for kind in preferred},
                **{kind: 0.82 for kind in secondary},
            }
        return result
    # Reserve the final available worker for collection/harvest logistics;
    # with fewer than two workers this branch was intentionally skipped above.
    result = {unit: {} for unit in range(unit_count)}
    result[unit_count - 1] = {
        "HARVEST": 1.35, "ANIMAL_HARVEST": 1.35,
        "COLLECT_FERTILIZER": 1.20, "PLANT": 0.75, "DIG": 0.80,
    }
    return result


def repair_execution_genome_v3(genome: ExecutionGenomeV3) -> ExecutionGenomeV3:
    if genome.chain_mode not in CHAIN_MODES:
        raise ValueError(f"unknown chain mode: {genome.chain_mode}")
    if genome.worker_role_mode not in WORKER_ROLE_MODES:
        raise ValueError(f"unknown worker role mode: {genome.worker_role_mode}")
    if genome.interrupt_policy not in INTERRUPT_POLICIES:
        raise ValueError(f"unknown interrupt policy: {genome.interrupt_policy}")
    if genome.transport_chain_mode not in TRANSPORT_CHAIN_MODES:
        raise ValueError(f"unknown transport chain mode: {genome.transport_chain_mode}")
    return replace(genome, scheduler=repair_execution_genome(genome.scheduler))


def execution_options_v3(genome: ExecutionGenomeV3) -> ExecutionOptions:
    """Map every V3 gene to a scheduler behaviour with compatibility defaults."""
    genome = repair_execution_genome_v3(genome)
    options = execution_options(genome.scheduler)
    if genome.interrupt_policy == "flexible":
        options = replace(options, task_switch_penalty=0.0, chain_commitment_hours=0)
    elif genome.interrupt_policy == "deadline_guarded":
        options = replace(
            options,
            deadline_weight=max(1.8, options.deadline_weight),
            chain_commitment_hours=min(2, options.chain_commitment_hours),
        )
    elif genome.interrupt_policy == "finish_chain":
        options = replace(
            options,
            task_switch_penalty=max(20.0, options.task_switch_penalty),
            chain_commitment_hours=max(3, options.chain_commitment_hours),
        )
    if genome.transport_chain_mode == "return_immediately":
        options = replace(options, transport_priority=True, transport_value_threshold=0.0)
    elif genome.transport_chain_mode == "value_gated":
        options = replace(options, transport_priority=True)
    else:
        options = replace(options, transport_priority=False)
    return replace(
        options,
        task_priority_multipliers=tuple(sorted(chain_task_multipliers(genome.chain_mode).items())),
        worker_role_mode=genome.worker_role_mode,
        interrupt_policy=genome.interrupt_policy,
    )


def random_execution_genome_v3(rng: random.Random) -> ExecutionGenomeV3:
    """Broad but legal initial population for execution-only EA."""
    scheduler = ExecutionGenome(
        deadline_weight=rng.uniform(0.3, 3.0),
        travel_cost_weight=rng.uniform(1.0, 12.0),
        task_switch_penalty=rng.uniform(0.0, 80.0),
        persistent_task_bonus=rng.uniform(0.0, 120.0),
        transport_value_threshold=rng.uniform(0.0, 500.0),
        reservation_strength=rng.choice((0.0, 0.5, 1.0)),
        day_end_feasibility_margin=rng.randint(0, 3),
        chain_commitment_hours=rng.randint(0, 6),
    )
    return repair_execution_genome_v3(ExecutionGenomeV3(
        scheduler=scheduler,
        chain_mode=rng.choice(CHAIN_MODES),
        worker_role_mode=rng.choice(WORKER_ROLE_MODES),
        interrupt_policy=rng.choice(INTERRUPT_POLICIES),
        transport_chain_mode=rng.choice(TRANSPORT_CHAIN_MODES),
    ))


def mutate_execution_genome_v3(
    genome: ExecutionGenomeV3, rng: random.Random, *, rate: float = 0.30,
) -> ExecutionGenomeV3:
    """Mixed discrete/continuous local mutation; invalid values are repaired."""
    genome = repair_execution_genome_v3(genome)
    values = asdict(genome.scheduler)
    steps = {
        "deadline_weight": 0.25, "travel_cost_weight": 1.0,
        "task_switch_penalty": 8.0, "persistent_task_bonus": 10.0,
        "transport_value_threshold": 40.0, "reservation_strength": 0.5,
        "day_end_feasibility_margin": 1, "chain_commitment_hours": 1,
    }
    for name, step in steps.items():
        if rng.random() < rate:
            values[name] += step * rng.choice((-1, 1))
    result = ExecutionGenomeV3(
        scheduler=ExecutionGenome(**values),
        chain_mode=(rng.choice(CHAIN_MODES) if rng.random() < rate else genome.chain_mode),
        worker_role_mode=(rng.choice(WORKER_ROLE_MODES) if rng.random() < rate else genome.worker_role_mode),
        interrupt_policy=(rng.choice(INTERRUPT_POLICIES) if rng.random() < rate else genome.interrupt_policy),
        transport_chain_mode=(rng.choice(TRANSPORT_CHAIN_MODES) if rng.random() < rate else genome.transport_chain_mode),
    )
    return repair_execution_genome_v3(result)


def crossover_execution_genome_v3(
    first: ExecutionGenomeV3, second: ExecutionGenomeV3, rng: random.Random,
) -> ExecutionGenomeV3:
    """Uniform crossover for the mixed execution genome."""
    first, second = repair_execution_genome_v3(first), repair_execution_genome_v3(second)
    numeric = {
        name: (getattr(first.scheduler, name) if rng.random() < 0.5 else getattr(second.scheduler, name))
        for name in asdict(first.scheduler)
    }
    return repair_execution_genome_v3(ExecutionGenomeV3(
        scheduler=ExecutionGenome(**numeric),
        chain_mode=first.chain_mode if rng.random() < 0.5 else second.chain_mode,
        worker_role_mode=first.worker_role_mode if rng.random() < 0.5 else second.worker_role_mode,
        interrupt_policy=first.interrupt_policy if rng.random() < 0.5 else second.interrupt_policy,
        transport_chain_mode=(
            first.transport_chain_mode if rng.random() < 0.5 else second.transport_chain_mode
        ),
    ))


def execution_genome_v3_from_dict(data: dict) -> ExecutionGenomeV3:
    expected = {"scheduler", "chain_mode", "worker_role_mode", "interrupt_policy", "transport_chain_mode"}
    missing, extra = expected - set(data), set(data) - expected
    if missing or extra:
        raise ValueError(f"ExecutionGenomeV3 schema mismatch; missing={sorted(missing)}, extra={sorted(extra)}")
    scheduler = execution_genome_from_dict(data["scheduler"])
    return repair_execution_genome_v3(ExecutionGenomeV3(
        scheduler=scheduler,
        chain_mode=str(data["chain_mode"]),
        worker_role_mode=str(data["worker_role_mode"]),
        interrupt_policy=str(data["interrupt_policy"]),
        transport_chain_mode=str(data["transport_chain_mode"]),
    ))


def execution_genome_from_dict(data: dict) -> ExecutionGenome:
    expected = set(asdict(E2_EXECUTION_GENOME))
    if set(data) != expected:
        missing, extra = sorted(expected - set(data)), sorted(set(data) - expected)
        raise ValueError(f"ExecutionGenome schema mismatch; missing={missing}, extra={extra}")
    return repair_execution_genome(ExecutionGenome(**data))
