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
    "cash_to_hire_threshold": 1_500, "cash_to_land_threshold": 1_500,
    "livestock_expansion_condition": 1_500, "market_hold_condition": 0.35,
    "town_demand_switch_threshold": 10, "endgame_horizon": 4,
    "workload_per_hand_limit": 12,
}
MAX_LLM_PATCH_FIELDS = 8


def patch_contract() -> dict[str, Any]:
    return {
        "max_changed_fields": MAX_LLM_PATCH_FIELDS,
        "allowed_numeric_fields": LLM_GENOME_PATCH_LIMITS,
        "forbidden": [
            "executor_profile", "productive_hours_per_unit", "persistent_task_bonus",
            "enable_fertilizer", "fertilizer_max_stock", "fertilizer_maximum_buy_price",
            "fertilize_wheat", "fertilize_carrot", "fertilize_tomato",
            "fertilize_strawberry", "fertilize_melon", "all code changes",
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
    }
    if any(candidate_values[field] != value for field, value in applied.items()):
        raise ValueError("genome patch violates a coupled genome constraint after repair")
    return candidate, {
        "schema": "llm_bounded_genome_patch_v1",
        "fixed_executor": fixed_executor,
        "changed_fields": altered,
        "candidate_genome": candidate_values,
    }
