"""One executable, fixed-schema genome for the policy-search pipeline.

The schema deliberately contains every mechanism the current ``FarmPolicy``
and executor can actually enact.  A zero crop/animal target or a disabled
fertilizer flag switches that mechanism off without changing feature shape.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import random

from .economy_model import CROP_ECONOMICS
from .models import (
    AnimalPlan, CropPlan, ExecutionOptions, FarmPolicy, FertilizerPlan,
    LandPlan, SellingPlan,
)


CROPS = ("WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON")
ANIMALS = (("GOOSE", "COOP"), ("COW", "PASTURE"), ("SHEEP", "PASTURE"))
ANIMAL_GENE = {"GOOSE": "target_geese", "COW": "target_cows", "SHEEP": "target_sheep"}
SEED_PRICES = {"WHEAT": 10, "CARROT": 20, "TOMATO": 50, "STRAWBERRY": 100, "MELON": 80}


@dataclass(frozen=True)
class UnifiedPolicyGenome:
    # Investment: a zero target disables a crop or animal mechanism.
    wheat_plots: int
    carrot_plots: int
    tomato_plots: int
    strawberry_plots: int
    melon_plots: int
    crop_stop_day: int
    harvest_age_offset: int
    target_geese: int
    target_cows: int
    target_sheep: int
    animal_purchase_last_day: int
    feed_reserve_days: int
    # Capital and expansion.
    max_hands: int
    minimum_cash_after_hire: int
    last_hiring_day: int
    target_quadrants: int
    minimum_cash_after_land: int
    land_purchase_start_day: int
    land_purchase_last_day: int
    # Recovery and market.
    minimum_price_ratio: float
    liquidate_day: int
    shed_pressure_limit: int
    impact_sorted: bool
    # Fertilizer is explicitly gated; crop flags decide eligible actions.
    enable_fertilizer: bool
    fertilizer_max_stock: int
    fertilizer_maximum_buy_price: int
    fertilize_wheat: bool
    fertilize_carrot: bool
    fertilize_tomato: bool
    fertilize_strawberry: bool
    fertilize_melon: bool
    # Every execution flag maps to a real ExecutionOptions field.
    global_task_scheduling: bool
    feasible_deadlines: bool
    reserve_targets: bool
    transport_priority: bool
    value_gated_chains: bool
    persistent_task_bonus: float


BASELINE_UNIFIED_GENOME = UnifiedPolicyGenome(
    0, 0, 10, 10, 20, 18, 0,
    0, 0, 0, 11, 3,
    8, 1200, 28, 2, 1500, 0, 18,
    0.0, 27, 80, False,
    False, 0, 100, False, False, False, False, False,
    True, True, True, False, False, 40.0,
)


def _clamp(value: int | float, low: int | float, high: int | float):
    return max(low, min(high, value))


def repair_unified_genome(genome: UnifiedPolicyGenome) -> UnifiedPolicyGenome:
    """Enforce the physical and seasonal constraints before policy creation."""
    values = asdict(genome)
    quadrants = int(_clamp(values["target_quadrants"], 1, 4))
    capacity = quadrants * 25
    for crop in CROPS:
        key = f"{crop.lower()}_plots"
        values[key] = int(_clamp(values[key], 0, capacity))
    while sum(values[f"{crop.lower()}_plots"] for crop in CROPS) > capacity:
        largest = max(CROPS, key=lambda crop: values[f"{crop.lower()}_plots"])
        values[f"{largest.lower()}_plots"] -= 1
    values.update({
        "crop_stop_day": int(_clamp(values["crop_stop_day"], 0, 29)),
        "harvest_age_offset": int(_clamp(values["harvest_age_offset"], -2, 3)),
        "target_geese": int(_clamp(values["target_geese"], 0, 12)),
        "target_cows": int(_clamp(values["target_cows"], 0, 12)),
        "target_sheep": int(_clamp(values["target_sheep"], 0, 12)),
        "animal_purchase_last_day": int(_clamp(values["animal_purchase_last_day"], 0, 20)),
        "feed_reserve_days": int(_clamp(values["feed_reserve_days"], 0, 6)),
        "max_hands": int(_clamp(values["max_hands"], 0, 14)),
        "minimum_cash_after_hire": int(_clamp(values["minimum_cash_after_hire"], 0, 5000)),
        "last_hiring_day": int(_clamp(values["last_hiring_day"], 0, 29)),
        "target_quadrants": quadrants,
        "minimum_cash_after_land": int(_clamp(values["minimum_cash_after_land"], 0, 6000)),
        "land_purchase_start_day": int(_clamp(values["land_purchase_start_day"], 0, 29)),
        "land_purchase_last_day": int(_clamp(values["land_purchase_last_day"], 0, 29)),
        "minimum_price_ratio": round(float(_clamp(values["minimum_price_ratio"], 0.0, 1.5)), 2),
        "liquidate_day": int(_clamp(values["liquidate_day"], 0, 29)),
        "shed_pressure_limit": int(_clamp(values["shed_pressure_limit"], 1, 150)),
        "fertilizer_max_stock": int(_clamp(values["fertilizer_max_stock"], 0, 20)),
        "fertilizer_maximum_buy_price": int(_clamp(values["fertilizer_maximum_buy_price"], 0, 500)),
        "persistent_task_bonus": round(float(_clamp(values["persistent_task_bonus"], 0.0, 200.0)), 1),
    })
    values["land_purchase_last_day"] = max(values["land_purchase_start_day"], values["land_purchase_last_day"])
    if not values["enable_fertilizer"]:
        values["fertilizer_max_stock"] = 0
    return UnifiedPolicyGenome(**values)


def unified_policy(genome: UnifiedPolicyGenome) -> FarmPolicy:
    """Map every active gene to a concrete current policy behavior."""
    genome = repair_unified_genome(genome)
    crops: list[CropPlan] = []
    for crop in CROPS:
        plots = getattr(genome, f"{crop.lower()}_plots")
        if plots <= 0:
            continue
        facts = CROP_ECONOMICS[crop]
        harvest = max(facts.first_yield_day, facts.max_yield_day + genome.harvest_age_offset)
        crops.append(CropPlan(crop, plots, SEED_PRICES[crop], harvest, genome.crop_stop_day))
    animals = tuple(
        AnimalPlan(
            animal, structure, getattr(genome, ANIMAL_GENE[animal]),
            genome.animal_purchase_last_day,
            care=True,
            collect_fertilizer=True,
            buy_feed=animal in {"COW", "SHEEP"},
            feed_reserve_days=genome.feed_reserve_days,
        )
        for animal, structure in ANIMALS
        if getattr(genome, ANIMAL_GENE[animal]) > 0
    )
    fertilizer_crops = tuple(
        crop for crop in CROPS if getattr(genome, f"fertilize_{crop.lower()}")
    )
    fertilizer = FertilizerPlan(
        enabled=bool(genome.enable_fertilizer and fertilizer_crops and genome.fertilizer_max_stock > 0),
        target_crops=fertilizer_crops or ("WHEAT",),
        max_stock=genome.fertilizer_max_stock,
        maximum_buy_price=genome.fertilizer_maximum_buy_price,
    )
    return FarmPolicy(
        crops=tuple(crops),
        max_hands_per_day=genome.max_hands,
        minimum_cash_after_hire=genome.minimum_cash_after_hire,
        last_hiring_day=genome.last_hiring_day,
        selling=SellingPlan(genome.minimum_price_ratio, genome.liquidate_day,
                            genome.shed_pressure_limit, genome.impact_sorted),
        fertilizer=fertilizer,
        animals=animals,
        land=LandPlan(genome.target_quadrants, genome.minimum_cash_after_land,
                      genome.land_purchase_start_day, genome.land_purchase_last_day),
        operating_cash_reserve=genome.minimum_cash_after_hire,
        global_task_scheduling=genome.global_task_scheduling,
        persistent_task_bonus=genome.persistent_task_bonus,
        execution=ExecutionOptions(
            feasible_deadlines=genome.feasible_deadlines,
            reserve_targets=genome.reserve_targets,
            transport_priority=genome.transport_priority,
            value_gated_chains=genome.value_gated_chains,
        ),
    )


def random_unified_genome(rng: random.Random) -> UnifiedPolicyGenome:
    """Sample a diverse mechanism-on/off population, then repair it."""
    enabled_fertilizer = rng.choice((False, True))
    return repair_unified_genome(UnifiedPolicyGenome(
        *(rng.randint(0, 25) for _ in CROPS), rng.randint(14, 23), rng.randint(-2, 3),
        rng.randint(0, 8), rng.randint(0, 10), rng.randint(0, 10), rng.randint(6, 14), rng.randint(1, 5),
        rng.randint(3, 12), rng.randrange(300, 3001, 100), rng.randint(15, 29),
        rng.randint(1, 4), rng.randrange(0, 4001, 100), rng.randint(0, 12), rng.randint(12, 22),
        round(rng.uniform(0.0, 1.3), 2), rng.randint(22, 29), rng.randint(30, 120), rng.choice((False, True)),
        enabled_fertilizer, rng.randint(0, 6), rng.randint(40, 220),
        *(rng.choice((False, True)) for _ in CROPS),
        rng.choice((False, True)), rng.choice((False, True)), rng.choice((False, True)),
        rng.choice((False, True)), rng.choice((False, True)), rng.uniform(0.0, 100.0),
    ))


def crossover_unified_genome(
    first: UnifiedPolicyGenome, second: UnifiedPolicyGenome, rng: random.Random,
) -> UnifiedPolicyGenome:
    """Uniform crossover keeps the fixed schema while mixing mechanisms."""
    return repair_unified_genome(UnifiedPolicyGenome(**{
        name: rng.choice((getattr(first, name), getattr(second, name)))
        for name in asdict(first)
    }))


def mutate_unified_genome(
    genome: UnifiedPolicyGenome, rng: random.Random, rate: float = 0.2,
) -> UnifiedPolicyGenome:
    """Local mixed-variable mutation; repair enforces all joint constraints."""
    values = asdict(genome)
    steps = {
        "wheat_plots": 3, "carrot_plots": 3, "tomato_plots": 3,
        "strawberry_plots": 3, "melon_plots": 3, "crop_stop_day": 1,
        "harvest_age_offset": 1, "target_geese": 1, "target_cows": 1,
        "target_sheep": 1, "animal_purchase_last_day": 1,
        "feed_reserve_days": 1, "max_hands": 1,
        "minimum_cash_after_hire": 200, "last_hiring_day": 1,
        "target_quadrants": 1, "minimum_cash_after_land": 200,
        "land_purchase_start_day": 1, "land_purchase_last_day": 1,
        "minimum_price_ratio": 0.1, "liquidate_day": 1,
        "shed_pressure_limit": 10, "fertilizer_max_stock": 1,
        "fertilizer_maximum_buy_price": 20, "persistent_task_bonus": 10.0,
    }
    for name, step in steps.items():
        if rng.random() < rate:
            values[name] += step * rng.choice((-1, 1))
    for name, value in list(values.items()):
        if isinstance(value, bool) and rng.random() < rate:
            values[name] = not value
    return repair_unified_genome(UnifiedPolicyGenome(**values))


def genome_dict(genome: UnifiedPolicyGenome) -> dict[str, int | float | bool]:
    return asdict(repair_unified_genome(genome))


def unified_genome_from_dict(values: dict[str, object]) -> UnifiedPolicyGenome:
    expected = {field.name for field in fields(UnifiedPolicyGenome)}
    if set(values) != expected:
        missing, extra = expected - set(values), set(values) - expected
        raise ValueError(f"unified genome schema mismatch: missing={sorted(missing)} extra={sorted(extra)}")
    return repair_unified_genome(UnifiedPolicyGenome(**values))
