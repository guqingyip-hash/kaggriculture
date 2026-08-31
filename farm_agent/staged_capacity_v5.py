"""Versioned V5 macro genome with explicit staged asset-capacity release.

V2 specifies static terminal targets. V5 keeps V2 immutable as its economic
base and adds temporal crop/herd caps, so V2 labels cannot contaminate V5.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import math

from .models import FarmPolicy, LandPlan, SellingPlan
from .strategy_compiler import CompiledStage, CompiledStrategy
from .unified_genome_v2 import UnifiedPolicyGenomeV2, repair_unified_genome_v2, unified_policy_v2


SCHEMA_VERSION = "staged_capacity_v5"


@dataclass(frozen=True)
class StagedCapacityGenomeV5:
    """V2 economics plus real, time-gated crop and herd capacity targets."""

    base: UnifiedPolicyGenomeV2
    bootstrap_crop_target: int
    production_crop_target: int
    bootstrap_crop_deadline_day: int
    animal_ramp_1_target: int
    animal_ramp_1_deadline_day: int
    animal_ramp_2_target: int
    animal_ramp_2_deadline_day: int
    minimum_cash_for_next_ramp: int


def _crop_total(base: UnifiedPolicyGenomeV2) -> int:
    return sum(getattr(base, f"{crop}_plots") for crop in ("wheat", "carrot", "tomato", "strawberry", "melon"))


def _animal_total(base: UnifiedPolicyGenomeV2) -> int:
    return base.target_geese + base.target_cows + base.target_sheep


def repair_staged_capacity_v5(genome: StagedCapacityGenomeV5) -> StagedCapacityGenomeV5:
    base = repair_unified_genome_v2(genome.base)
    crop_limit, animal_limit = _crop_total(base), _animal_total(base)
    recovery_day = max(4, base.liquidate_day)
    bootstrap_day = min(max(0, int(genome.bootstrap_crop_deadline_day)), max(0, recovery_day - 4))
    ramp_one_day = min(max(bootstrap_day + 1, int(genome.animal_ramp_1_deadline_day)), max(1, recovery_day - 3))
    ramp_two_day = min(max(ramp_one_day + 1, int(genome.animal_ramp_2_deadline_day)), max(2, recovery_day - 2))
    bootstrap_crop = min(crop_limit, max(0, int(genome.bootstrap_crop_target)))
    production_crop = min(crop_limit, max(bootstrap_crop, int(genome.production_crop_target)))
    ramp_one = min(animal_limit, max(0, int(genome.animal_ramp_1_target)))
    ramp_two = min(animal_limit, max(ramp_one, int(genome.animal_ramp_2_target)))
    return StagedCapacityGenomeV5(
        base, bootstrap_crop, production_crop, bootstrap_day, ramp_one, ramp_one_day,
        ramp_two, ramp_two_day, min(6000, max(0, int(genome.minimum_cash_for_next_ramp))),
    )


def staged_genome_v5_dict(genome: StagedCapacityGenomeV5) -> dict[str, object]:
    values = asdict(repair_staged_capacity_v5(genome))
    values["schema_version"] = SCHEMA_VERSION
    return values


def staged_genome_v5_from_dict(values: dict[str, object]) -> StagedCapacityGenomeV5:
    expected = {
        "schema_version", "base", "bootstrap_crop_target", "production_crop_target",
        "bootstrap_crop_deadline_day", "animal_ramp_1_target", "animal_ramp_1_deadline_day",
        "animal_ramp_2_target", "animal_ramp_2_deadline_day", "minimum_cash_for_next_ramp",
    }
    if set(values) != expected or values["schema_version"] != SCHEMA_VERSION:
        raise ValueError("staged V5 genome schema mismatch")
    return repair_staged_capacity_v5(StagedCapacityGenomeV5(
        UnifiedPolicyGenomeV2(**values["base"]),
        int(values["bootstrap_crop_target"]), int(values["production_crop_target"]),
        int(values["bootstrap_crop_deadline_day"]), int(values["animal_ramp_1_target"]),
        int(values["animal_ramp_1_deadline_day"]), int(values["animal_ramp_2_target"]),
        int(values["animal_ramp_2_deadline_day"]), int(values["minimum_cash_for_next_ramp"]),
    ))


def _allocate(plans: tuple, target: int, field: str) -> tuple:
    """Proportionally cap immutable plans while keeping exactly target units."""
    total = sum(max(0, int(getattr(plan, field))) for plan in plans)
    if not plans or total <= 0 or target <= 0:
        return tuple(replace(plan, **{field: 0}) for plan in plans)
    target = min(total, target)
    raw = [target * int(getattr(plan, field)) / total for plan in plans]
    allocated = [min(int(getattr(plan, field)), math.floor(value)) for plan, value in zip(plans, raw)]
    left = target - sum(allocated)
    for index in sorted(range(len(plans)), key=lambda item: raw[item] - allocated[item], reverse=True):
        if left <= 0:
            break
        if allocated[index] < int(getattr(plans[index], field)):
            allocated[index] += 1
            left -= 1
    return tuple(replace(plan, **{field: allocated[index]}) for index, plan in enumerate(plans))


def _with_caps(policy: FarmPolicy, crop_target: int, animal_target: int, cash_floor: int | None = None) -> FarmPolicy:
    crops = _allocate(policy.crops, crop_target, "target_plots")
    animals = _allocate(policy.animals, animal_target, "target_count")
    if cash_floor is not None:
        animals = tuple(replace(plan, minimum_cash_after_purchase=max(plan.minimum_cash_after_purchase, cash_floor)) for plan in animals)
    return replace(policy, crops=crops, animals=animals)


def _recovery(policy: FarmPolicy) -> FarmPolicy:
    return replace(
        policy, max_hands_per_day=min(policy.max_hands_per_day, 8),
        last_hiring_day=min(policy.last_hiring_day, 26),
        selling=SellingPlan(0.0, policy.selling.liquidate_from_day, 1, True),
        land=LandPlan(target_quadrants=1),
        animals=tuple(replace(plan, last_purchase_day=min(plan.last_purchase_day, 0)) for plan in policy.animals),
    )


def compile_staged_capacity_v5(genome: StagedCapacityGenomeV5, *, executor_id: str = "E2_transport_chain") -> CompiledStrategy:
    """Compile a committed route whose stage caps change real policy targets."""
    genome = repair_staged_capacity_v5(genome)
    base = unified_policy_v2(genome.base)
    recovery_day = max(4, genome.base.liquidate_day)
    bootstrap = replace(_with_caps(base, genome.bootstrap_crop_target, 0), land=LandPlan(target_quadrants=1))
    ramp_one = _with_caps(base, genome.production_crop_target, genome.animal_ramp_1_target, genome.minimum_cash_for_next_ramp)
    ramp_two = _with_caps(base, genome.production_crop_target, genome.animal_ramp_2_target, genome.minimum_cash_for_next_ramp)
    compound = _with_caps(base, genome.production_crop_target, _animal_total(genome.base), genome.minimum_cash_for_next_ramp)
    stages = (
        CompiledStage("bootstrap_capacity", 0, genome.bootstrap_crop_deadline_day, bootstrap,
                      "Attempt bounded bootstrap crop capacity before animal capital is released.", "Reach bootstrap deadline."),
        CompiledStage("animal_ramp_one", genome.bootstrap_crop_deadline_day + 1, genome.animal_ramp_1_deadline_day, ramp_one,
                      "Release first herd capacity under its cash floor.", "Reach first ramp deadline."),
        CompiledStage("animal_ramp_two", genome.animal_ramp_1_deadline_day + 1, genome.animal_ramp_2_deadline_day, ramp_two,
                      "Release second herd capacity under its cash floor.", "Reach second ramp deadline."),
        CompiledStage("compound_production", genome.animal_ramp_2_deadline_day + 1, recovery_day - 1, compound,
                      "Maintain configured production capacity after staged release.", "Enter recovery."),
        CompiledStage("recovery_and_liquidation", recovery_day, 29, _recovery(compound),
                      "Stop capital commitments and convert inventory to cash.", "End of episode."),
    )
    return CompiledStrategy("compiled_v5_staged_capacity", executor_id, stages)
