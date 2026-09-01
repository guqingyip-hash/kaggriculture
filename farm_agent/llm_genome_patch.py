"""Bounded application of LLM-proposed high-level genome changes.

The language model can propose a small numeric neighbourhood around an
empirically successful genome.  It cannot select an executor, alter Python
code, change schemas, or make unbounded jumps through the search space.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .unified_genome_v2 import (
    UnifiedPolicyGenomeV2,
    repair_unified_genome_v2,
    unified_genome_v2_from_dict,
)


# Each value is the largest permitted one-step absolute change.  The list is
# deliberately high-level only: executor and task-routing parameters remain
# fixed while macro strategy is being studied.
LLM_GENOME_PATCH_LIMITS: dict[str, int | float] = {
    "wheat_plots": 10, "carrot_plots": 10, "tomato_plots": 10,
    "strawberry_plots": 10, "melon_plots": 10, "crop_stop_day": 5,
    "target_geese": 4, "target_cows": 4, "target_sheep": 4,
    "animal_purchase_start_day": 5, "animal_purchase_last_day": 5,
    "animal_max_daily_purchase": 3, "animal_min_cash_after_purchase": 1_500,
    "feed_reserve_days": 2, "max_hands": 3, "minimum_cash_after_hire": 1_500,
    "operating_cash_reserve": 1_500, "last_hiring_day": 5,
    "target_quadrants": 1, "minimum_cash_after_land": 1_500,
    "land_purchase_start_day": 5, "land_purchase_last_day": 5,
    "minimum_productive_occupancy": 0.30, "seed_budget_after_purchase": 1_000,
    "liquidate_day": 5, "shed_pressure_limit": 30,
    "wheat_minimum_price_ratio": 0.35, "carrot_minimum_price_ratio": 0.35,
    "tomato_minimum_price_ratio": 0.35, "strawberry_minimum_price_ratio": 0.35,
    "melon_minimum_price_ratio": 0.35, "egg_minimum_price_ratio": 0.35,
    "milk_minimum_price_ratio": 0.35, "wool_minimum_price_ratio": 0.35,
}
LLM_PHASE_PATCH_LIMITS: dict[str, int | float] = {
    "cash_to_hire_threshold": 1_500,
    "cash_to_land_threshold": 1_500,
    "livestock_expansion_condition": 1_500,
    "market_hold_condition": 0.35,
    "town_demand_switch_threshold": 10,
    "endgame_horizon": 4,
    "workload_per_hand_limit": 12,
}
MAX_LLM_PATCH_FIELDS = 8

# Execution changes are a distinct causal layer.  They may select one existing
# tested plugin and tune only the numeric execution-facing fields already in
# the V2 schema.  They never coexist with a macro patch in one proposal.
LLM_EXECUTION_PATCH_LIMITS: dict[str, int | float] = {
    "transport_priority_from_day": 8,
    "productive_hours_per_unit": 12,
    "persistent_task_bonus": 60.0,
}
LLM_EXECUTION_PROFILES = {
    "E0_local", "E1_deadline_reservation", "E2_transport_chain",
    "E3_quadrant_workload", "E4_deadline_first", "E5_value_gated_chain",
    "E6_reservation_workload", "E7_guarded_late_chain",
}

# These are resource controls, not arbitrary source-code permissions.  They
# provide an LLM enough leverage to request stronger evidence without letting
# it create an unbounded local workload.
LLM_EXPERIMENT_LIMITS: dict[str, tuple[int, int]] = {
    "macro_r1_candidates": (250, 2_000),
    "macro_r2_candidates": (100, 1_000),
    "execution_r1_candidates": (5, 100),
    "execution_r2_seed_count": (2, 40),
    "rollout_workers": (1, 8),
}
LLM_SEARCH_SPACE_GROUPS = {
    "transfer", "livestock", "crop_market", "exploration", "phase_control",
}


def patch_contract() -> dict[str, Any]:
    return {
        "exactly_one_change_layer": ["macro", "phase", "execution", "search_space"],
        "max_changed_fields_per_layer": MAX_LLM_PATCH_FIELDS,
        "macro_allowed_numeric_fields": LLM_GENOME_PATCH_LIMITS,
        "phase_allowed_numeric_fields": LLM_PHASE_PATCH_LIMITS,
        "execution_allowed_numeric_fields": LLM_EXECUTION_PATCH_LIMITS,
        "execution_allowed_profiles": sorted(LLM_EXECUTION_PROFILES),
        "experiment_budget_limits": LLM_EXPERIMENT_LIMITS,
        "search_space_groups": sorted(LLM_SEARCH_SPACE_GROUPS),
        "forbidden": [
            "mixing macro and execution changes in one proposal",
            "arbitrary Python edits", "schema changes", "filesystem commands",
            "network commands", "submission edits",
            "enable_fertilizer", "fertilizer_max_stock", "fertilizer_maximum_buy_price",
            "fertilize_wheat", "fertilize_carrot", "fertilize_tomato",
            "fertilize_strawberry", "fertilize_melon",
        ],
    }


def apply_llm_genome_patch(
    base: UnifiedPolicyGenomeV2 | dict[str, Any], changes: dict[str, Any], *,
    fixed_executor: str = "E2_transport_chain",
) -> tuple[UnifiedPolicyGenomeV2, dict[str, Any]]:
    """Validate and apply a small LLM-generated macro patch.

    Rejection is intentional.  A model proposal that breaks the search
    contract must not be silently clamped into an unknown candidate.
    """
    if not isinstance(changes, dict) or not changes:
        raise ValueError("genome patch must contain at least one change")
    if len(changes) > MAX_LLM_PATCH_FIELDS:
        raise ValueError(f"genome patch changes more than {MAX_LLM_PATCH_FIELDS} fields")
    unknown = set(changes) - set(LLM_GENOME_PATCH_LIMITS)
    if unknown:
        raise ValueError("genome patch contains forbidden fields: " + ", ".join(sorted(unknown)))

    genome = (
        base if isinstance(base, UnifiedPolicyGenomeV2)
        else unified_genome_v2_from_dict(base)
    )
    values = asdict(repair_unified_genome_v2(genome))
    applied: dict[str, int | float] = {}
    for field, proposed in changes.items():
        current = values[field]
        if isinstance(current, bool) or not isinstance(proposed, (int, float)) or isinstance(proposed, bool):
            raise ValueError(f"genome patch value for {field} must be numeric")
        if abs(float(proposed) - float(current)) > float(LLM_GENOME_PATCH_LIMITS[field]):
            raise ValueError(f"genome patch jump for {field} exceeds local bound")
        if isinstance(current, int) and not isinstance(current, bool) and int(proposed) != proposed:
            raise ValueError(f"genome patch value for {field} must be an integer")
        values[field] = int(proposed) if isinstance(current, int) else round(float(proposed), 2)
        applied[field] = values[field]

    values["executor_profile"] = fixed_executor
    candidate = repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))
    candidate_values = asdict(candidate)
    altered = {
        field: {"from": asdict(genome)[field], "to": candidate_values[field]}
        for field in applied
        if candidate_values[field] != asdict(genome)[field]
    }
    if not altered:
        raise ValueError("genome patch must contain at least one actual change")
    if any(candidate_values[field] != value for field, value in applied.items()):
        raise ValueError("genome patch violates a coupled genome constraint after repair")
    return candidate, {
        "schema": "llm_bounded_genome_patch_v1",
        "fixed_executor": fixed_executor,
        "changed_fields": altered,
        "candidate_genome": candidate_values,
    }


def apply_llm_phase_patch(
    base: UnifiedPolicyGenomeV2 | dict[str, Any], changes: dict[str, Any], *,
    fixed_executor: str = "E2_transport_chain",
) -> tuple[UnifiedPolicyGenomeV2, dict[str, Any]]:
    """Apply only phase-controller controls, preserving macro and execution."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("phase patch must contain at least one change")
    if len(changes) > MAX_LLM_PATCH_FIELDS:
        raise ValueError(f"phase patch changes more than {MAX_LLM_PATCH_FIELDS} fields")
    unknown = set(changes) - set(LLM_PHASE_PATCH_LIMITS)
    if unknown:
        raise ValueError("phase patch contains forbidden fields: " + ", ".join(sorted(unknown)))
    genome = base if isinstance(base, UnifiedPolicyGenomeV2) else unified_genome_v2_from_dict(base)
    values = asdict(repair_unified_genome_v2(genome))
    applied: dict[str, int | float] = {}
    for field, proposed in changes.items():
        current = values[field]
        if not isinstance(proposed, (int, float)) or isinstance(proposed, bool):
            raise ValueError(f"phase patch value for {field} must be numeric")
        if abs(float(proposed) - float(current)) > float(LLM_PHASE_PATCH_LIMITS[field]):
            raise ValueError(f"phase patch jump for {field} exceeds local bound")
        if isinstance(current, int) and int(proposed) != proposed:
            raise ValueError(f"phase patch value for {field} must be an integer")
        values[field] = int(proposed) if isinstance(current, int) else round(float(proposed), 2)
        applied[field] = values[field]
    values["executor_profile"] = fixed_executor
    candidate = repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))
    candidate_values = asdict(candidate)
    if any(candidate_values[field] != value for field, value in applied.items()):
        raise ValueError("phase patch violates a schema constraint after repair")
    altered = {
        field: {"from": asdict(genome)[field], "to": candidate_values[field]}
        for field in applied
        if candidate_values[field] != asdict(genome)[field]
    }
    if not altered:
        raise ValueError("phase patch must contain at least one actual change")
    return candidate, {
        "schema": "llm_bounded_phase_patch_v1",
        "fixed_executor": fixed_executor,
        "changed_fields": altered,
        "candidate_genome": candidate_values,
    }


def apply_llm_execution_patch(
    base: UnifiedPolicyGenomeV2 | dict[str, Any], changes: dict[str, Any],
) -> tuple[UnifiedPolicyGenomeV2, dict[str, Any]]:
    """Apply one bounded execution-layer proposal while preserving macro genes."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("execution patch must contain at least one change")
    if len(changes) > MAX_LLM_PATCH_FIELDS:
        raise ValueError(f"execution patch changes more than {MAX_LLM_PATCH_FIELDS} fields")
    allowed = set(LLM_EXECUTION_PATCH_LIMITS) | {"executor_profile"}
    unknown = set(changes) - allowed
    if unknown:
        raise ValueError("execution patch contains forbidden fields: " + ", ".join(sorted(unknown)))
    genome = base if isinstance(base, UnifiedPolicyGenomeV2) else unified_genome_v2_from_dict(base)
    values = asdict(repair_unified_genome_v2(genome))
    applied: dict[str, Any] = {}
    for field, proposed in changes.items():
        if field == "executor_profile":
            if proposed not in LLM_EXECUTION_PROFILES:
                raise ValueError("execution patch selected an unknown executor profile")
            values[field] = proposed
            applied[field] = proposed
            continue
        current = values[field]
        if not isinstance(proposed, (int, float)) or isinstance(proposed, bool):
            raise ValueError(f"execution patch value for {field} must be numeric")
        if abs(float(proposed) - float(current)) > float(LLM_EXECUTION_PATCH_LIMITS[field]):
            raise ValueError(f"execution patch jump for {field} exceeds local bound")
        if isinstance(current, int) and int(proposed) != proposed:
            raise ValueError(f"execution patch value for {field} must be an integer")
        values[field] = int(proposed) if isinstance(current, int) else round(float(proposed), 2)
        applied[field] = values[field]
    candidate = repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))
    candidate_values = asdict(candidate)
    if any(candidate_values[field] != value for field, value in applied.items()):
        raise ValueError("execution patch violates a schema constraint after repair")
    altered = {
        field: {"from": asdict(genome)[field], "to": candidate_values[field]}
        for field in applied
        if candidate_values[field] != asdict(genome)[field]
    }
    if not altered:
        raise ValueError("execution patch must contain at least one actual change")
    return candidate, {
        "schema": "llm_bounded_execution_patch_v1",
        "changed_fields": altered,
        "candidate_genome": candidate_values,
    }


def validate_experiment_budget_patch(changes: dict[str, Any]) -> dict[str, int]:
    """Validate bounded experiment-size changes requested alongside one layer."""
    if not isinstance(changes, dict):
        raise ValueError("experiment_budget must be an object")
    unknown = set(changes) - set(LLM_EXPERIMENT_LIMITS)
    if unknown:
        raise ValueError("experiment budget contains forbidden fields: " + ", ".join(sorted(unknown)))
    result: dict[str, int] = {}
    for field, value in changes.items():
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"experiment budget value for {field} must be an integer")
        low, high = LLM_EXPERIMENT_LIMITS[field]
        if not low <= value <= high:
            raise ValueError(f"experiment budget value for {field} is outside [{low}, {high}]")
        result[field] = value
    return result


def validate_search_space_patch(value: dict[str, Any]) -> dict[str, Any]:
    """Validate an expand/contract proposal without allowing arbitrary code."""
    if not isinstance(value, dict):
        raise ValueError("search_space must be an object")
    mode = value.get("mode")
    groups = value.get("gene_groups")
    if mode not in {"expand", "contract"}:
        raise ValueError("search_space mode must be expand or contract")
    if not isinstance(groups, list) or not groups or len(groups) > len(LLM_SEARCH_SPACE_GROUPS):
        raise ValueError("search_space must select one or more gene groups")
    if any(group not in LLM_SEARCH_SPACE_GROUPS for group in groups):
        raise ValueError("search_space contains an unknown gene group")
    return {
        "mode": mode,
        "gene_groups": sorted(set(groups)),
        "experiment_budget": validate_experiment_budget_patch(value.get("experiment_budget", {})),
    }
