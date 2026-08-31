"""Soft static route checks for V2 genomes.

These checks flag structural time/capacity pressure.  They cannot prove a
route is bad because prices, Town demand, actions, and cash flow are dynamic.
No caller should use them as an automatic candidate deletion rule.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .economics import ANIMAL_COSTS, LAND_PRICES
from .economy_model import CROP_ECONOMICS
from .unified_genome_v2 import CROPS, UnifiedPolicyGenomeV2, repair_unified_genome_v2


def assess_route_feasibility(genome: UnifiedPolicyGenomeV2) -> dict[str, Any]:
    genome = repair_unified_genome_v2(genome)
    structural_flags: list[dict[str, Any]] = []
    pressure_flags: list[dict[str, Any]] = []

    for crop in CROPS:
        plots = getattr(genome, f"{crop.lower()}_plots")
        if plots and genome.crop_stop_day + CROP_ECONOMICS[crop].first_yield_day > genome.liquidate_day:
            pressure_flags.append({
                "code": "late_crop_stop_window", "crop": crop,
                "detail": "The final allowed planting day cannot reach first yield before liquidation; earlier planting can still work.",
            })

    purchase_days = genome.animal_purchase_last_day - genome.animal_purchase_start_day + 1
    animal_targets = {
        "GOOSE": genome.target_geese, "COW": genome.target_cows, "SHEEP": genome.target_sheep,
    }
    for animal, target in animal_targets.items():
        purchasable = purchase_days * genome.animal_max_daily_purchase
        if target > purchasable:
            structural_flags.append({
                "code": "animal_purchase_window_too_short", "animal": animal,
                "target_animals": target, "maximum_purchasable": purchasable,
            })

    animal_total = sum(animal_targets.values())
    crop_total = sum(getattr(genome, f"{crop.lower()}_plots") for crop in CROPS)
    daily_service_actions = crop_total * 2.5 + animal_total * 4.0
    daily_capacity = (1 + genome.max_hands) * genome.productive_hours_per_unit
    if daily_service_actions > daily_capacity:
        pressure_flags.append({
            "code": "workload_overcommitment", "estimated_daily_actions": round(daily_service_actions, 1),
            "modelled_daily_capacity": daily_capacity,
        })

    animal_cost = (
        genome.target_geese * ANIMAL_COSTS["GOOSE"]
        + genome.target_cows * ANIMAL_COSTS["COW"]
        + genome.target_sheep * ANIMAL_COSTS["SHEEP"]
    )
    required_animal_cash = animal_cost + max(genome.operating_cash_reserve, genome.animal_min_cash_after_purchase)
    if animal_total and required_animal_cash > 3000:
        pressure_flags.append({
            "code": "staged_animal_capital_pressure", "modelled_commitment": required_animal_cash,
            "initial_cash": 3000,
            "detail": "Soft flag: purchases may be financed by earlier route income.",
        })

    land_cost = sum(LAND_PRICES[:max(0, genome.target_quadrants - 1)])
    required_land_cash = land_cost + max(genome.operating_cash_reserve, genome.minimum_cash_after_land) + genome.seed_budget_after_purchase
    if genome.target_quadrants > 1 and required_land_cash > 3000:
        pressure_flags.append({
            "code": "staged_land_capital_pressure", "modelled_commitment": required_land_cash,
            "initial_cash": 3000,
            "detail": "Soft flag: land is intentionally a later-stage commitment.",
        })

    if (genome.target_cows + genome.target_sheep) and genome.animal_purchase_last_day >= 28:
        pressure_flags.append({"code": "late_feed_dependent_purchase", "last_purchase_day": genome.animal_purchase_last_day})

    return {
        "kind": "route_feasibility_v1",
        "genome": asdict(genome),
        "structural_flags": structural_flags,
        "pressure_flags": pressure_flags,
        "structural_ok": not structural_flags,
        "note": "This is a soft diagnostic. It must not delete or repair an economically stressful candidate.",
    }


def aggregate_feasibility(genomes: list[UnifiedPolicyGenomeV2]) -> dict[str, Any]:
    reports = [assess_route_feasibility(genome) for genome in genomes]
    structural = {}
    pressure = {}
    for report in reports:
        for flag in report["structural_flags"]:
            structural[flag["code"]] = structural.get(flag["code"], 0) + 1
        for flag in report["pressure_flags"]:
            pressure[flag["code"]] = pressure.get(flag["code"], 0) + 1
    return {
        "kind": "route_feasibility_population_v1", "population_size": len(genomes),
        "structural_ok_rows": sum(report["structural_ok"] for report in reports),
        "structural_flag_counts": structural, "pressure_flag_counts": pressure,
        "reports": reports,
    }
