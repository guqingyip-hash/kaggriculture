"""Versioned V2 policy genome for surrogate-assisted strategy search.

V1 remains immutable for reproducible historical labels.  V2 separates
operating cash from hiring cash, makes livestock investment temporal, adds
product-level selling thresholds, and selects one pluggable execution profile.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import random

from .economy_model import CROP_ECONOMICS
from .execution_profiles import EXECUTION_PROFILES
from .models import AnimalPlan, CropPlan, ExecutionOptions, FarmPolicy, FertilizerPlan, LandPlan, SellingPlan


SCHEMA_VERSION = "unified_v2"
CROPS = ("WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON")
PRODUCTS = ("WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON", "EGG", "MILK", "WOOL")
ANIMALS = (("GOOSE", "COOP", "target_geese"), ("COW", "PASTURE", "target_cows"), ("SHEEP", "PASTURE", "target_sheep"))
SEED_PRICES = {"WHEAT": 10, "CARROT": 20, "TOMATO": 50, "STRAWBERRY": 100, "MELON": 80}


@dataclass(frozen=True)
class UnifiedPolicyGenomeV2:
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
    animal_purchase_start_day: int
    animal_purchase_last_day: int
    animal_max_daily_purchase: int
    animal_min_cash_after_purchase: int
    feed_reserve_days: int
    max_hands: int
    minimum_cash_after_hire: int
    operating_cash_reserve: int
    last_hiring_day: int
    target_quadrants: int
    minimum_cash_after_land: int
    land_purchase_start_day: int
    land_purchase_last_day: int
    minimum_productive_occupancy: float
    seed_budget_after_purchase: int
    liquidate_day: int
    shed_pressure_limit: int
    impact_sorted: bool
    wheat_minimum_price_ratio: float
    carrot_minimum_price_ratio: float
    tomato_minimum_price_ratio: float
    strawberry_minimum_price_ratio: float
    melon_minimum_price_ratio: float
    egg_minimum_price_ratio: float
    milk_minimum_price_ratio: float
    wool_minimum_price_ratio: float
    enable_fertilizer: bool
    fertilizer_max_stock: int
    fertilizer_maximum_buy_price: int
    fertilize_wheat: bool
    fertilize_carrot: bool
    fertilize_tomato: bool
    fertilize_strawberry: bool
    fertilize_melon: bool
    executor_profile: str
    transport_priority_from_day: int
    productive_hours_per_unit: int
    persistent_task_bonus: float
    # Phase-controller genes.  Zero is the compatibility default for labels
    # generated before the controller existed; positive values activate a
    # state-gated rule in the compiled route.
    cash_to_hire_threshold: int = 0
    cash_to_land_threshold: int = 0
    livestock_expansion_condition: int = 0
    market_hold_condition: float = 0.0
    town_demand_switch_threshold: int = 0
    endgame_horizon: int = 0
    workload_per_hand_limit: int = 0


BASELINE_UNIFIED_GENOME_V2 = UnifiedPolicyGenomeV2(
    0, 0, 10, 10, 20, 18, 0,
    0, 0, 0, 0, 11, 99, 0, 3,
    8, 1200, 1500, 28,
    2, 1500, 0, 18, 0.0, 0,
    27, 80, False,
    0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
    False, 0, 100, False, False, False, False, False,
    "E2_transport_chain", 18, 20, 40.0,
)


def _clamp(value: int | float, low: int | float, high: int | float):
    return max(low, min(high, value))


def repair_unified_genome_v2(genome: UnifiedPolicyGenomeV2) -> UnifiedPolicyGenomeV2:
    values = asdict(genome)
    quadrants = int(_clamp(values["target_quadrants"], 1, 4))
    capacity = quadrants * 25
    for crop in CROPS:
        key = f"{crop.lower()}_plots"
        values[key] = int(_clamp(values[key], 0, capacity))
    while sum(values[f"{crop.lower()}_plots"] for crop in CROPS) > capacity:
        largest = max(CROPS, key=lambda crop: values[f"{crop.lower()}_plots"])
        values[f"{largest.lower()}_plots"] -= 1
    for key in ("target_geese", "target_cows", "target_sheep"):
        values[key] = int(_clamp(values[key], 0, 12))
    values.update({
        "crop_stop_day": int(_clamp(values["crop_stop_day"], 0, 29)),
        "harvest_age_offset": int(_clamp(values["harvest_age_offset"], -2, 3)),
        "animal_purchase_start_day": int(_clamp(values["animal_purchase_start_day"], 0, 25)),
        "animal_purchase_last_day": int(_clamp(values["animal_purchase_last_day"], 0, 25)),
        "animal_max_daily_purchase": int(_clamp(values["animal_max_daily_purchase"], 1, 12)),
        "animal_min_cash_after_purchase": int(_clamp(values["animal_min_cash_after_purchase"], 0, 6000)),
        "feed_reserve_days": int(_clamp(values["feed_reserve_days"], 0, 6)),
        "max_hands": int(_clamp(values["max_hands"], 0, 14)),
        "minimum_cash_after_hire": int(_clamp(values["minimum_cash_after_hire"], 0, 5000)),
        "operating_cash_reserve": int(_clamp(values["operating_cash_reserve"], 0, 6000)),
        "last_hiring_day": int(_clamp(values["last_hiring_day"], 0, 29)),
        "target_quadrants": quadrants,
        "minimum_cash_after_land": int(_clamp(values["minimum_cash_after_land"], 0, 6000)),
        "land_purchase_start_day": int(_clamp(values["land_purchase_start_day"], 0, 29)),
        "land_purchase_last_day": int(_clamp(values["land_purchase_last_day"], 0, 29)),
        "minimum_productive_occupancy": round(float(_clamp(values["minimum_productive_occupancy"], 0.0, 1.0)), 2),
        "seed_budget_after_purchase": int(_clamp(values["seed_budget_after_purchase"], 0, 4000)),
        "liquidate_day": int(_clamp(values["liquidate_day"], 0, 29)),
        "shed_pressure_limit": int(_clamp(values["shed_pressure_limit"], 1, 150)),
        "fertilizer_max_stock": int(_clamp(values["fertilizer_max_stock"], 0, 20)),
        "fertilizer_maximum_buy_price": int(_clamp(values["fertilizer_maximum_buy_price"], 0, 500)),
        "transport_priority_from_day": int(_clamp(values["transport_priority_from_day"], 0, 29)),
        "productive_hours_per_unit": int(_clamp(values["productive_hours_per_unit"], 4, 48)),
        "persistent_task_bonus": round(float(_clamp(values["persistent_task_bonus"], 0.0, 200.0)), 1),
        "cash_to_hire_threshold": int(_clamp(values["cash_to_hire_threshold"], 0, 6000)),
        "cash_to_land_threshold": int(_clamp(values["cash_to_land_threshold"], 0, 6000)),
        "livestock_expansion_condition": int(_clamp(values["livestock_expansion_condition"], 0, 6000)),
        "market_hold_condition": round(float(_clamp(values["market_hold_condition"], 0.0, 1.5)), 2),
        "town_demand_switch_threshold": int(_clamp(values["town_demand_switch_threshold"], 0, 30)),
        "endgame_horizon": int(_clamp(values["endgame_horizon"], 0, 10)),
        "workload_per_hand_limit": int(_clamp(values["workload_per_hand_limit"], 0, 48)),
    })
    for product in PRODUCTS:
        key = f"{product.lower()}_minimum_price_ratio"
        values[key] = round(float(_clamp(values[key], 0.0, 1.5)), 2)
    values["animal_purchase_last_day"] = max(
        values["animal_purchase_start_day"], values["animal_purchase_last_day"]
    )
    values["land_purchase_last_day"] = max(
        values["land_purchase_start_day"], values["land_purchase_last_day"]
    )
    if values["executor_profile"] not in EXECUTION_PROFILES:
        values["executor_profile"] = "E2_transport_chain"
    if not values["enable_fertilizer"]:
        values["fertilizer_max_stock"] = 0
    return UnifiedPolicyGenomeV2(**values)


def unified_policy_v2(genome: UnifiedPolicyGenomeV2) -> FarmPolicy:
    genome = repair_unified_genome_v2(genome)
    crops = []
    for crop in CROPS:
        plots = getattr(genome, f"{crop.lower()}_plots")
        if plots:
            facts = CROP_ECONOMICS[crop]
            harvest = max(facts.first_yield_day, facts.max_yield_day + genome.harvest_age_offset)
            crops.append(CropPlan(crop, plots, SEED_PRICES[crop], harvest, genome.crop_stop_day))
    animals = tuple(
        AnimalPlan(
            animal=animal, structure=structure, target_count=getattr(genome, target_key),
            last_purchase_day=genome.animal_purchase_last_day, care=True,
            collect_fertilizer=True, buy_feed=animal in {"COW", "SHEEP"},
            feed_reserve_days=genome.feed_reserve_days,
            earliest_purchase_day=genome.animal_purchase_start_day,
            max_daily_purchase=genome.animal_max_daily_purchase,
            minimum_cash_after_purchase=genome.animal_min_cash_after_purchase,
        )
        for animal, structure, target_key in ANIMALS
        if getattr(genome, target_key) > 0
    )
    fertilizer_crops = tuple(crop for crop in CROPS if getattr(genome, f"fertilize_{crop.lower()}"))
    product_ratios = tuple(
        (product, getattr(genome, f"{product.lower()}_minimum_price_ratio"))
        for product in PRODUCTS
    )
    return FarmPolicy(
        crops=tuple(crops), max_hands_per_day=genome.max_hands,
        minimum_cash_after_hire=genome.minimum_cash_after_hire,
        operating_cash_reserve=genome.operating_cash_reserve,
        last_hiring_day=genome.last_hiring_day,
        selling=SellingPlan(0.0, genome.liquidate_day, genome.shed_pressure_limit,
                            genome.impact_sorted, product_ratios),
        fertilizer=FertilizerPlan(
            enabled=bool(genome.enable_fertilizer and fertilizer_crops and genome.fertilizer_max_stock),
            target_crops=fertilizer_crops or ("WHEAT",),
            max_stock=genome.fertilizer_max_stock,
            maximum_buy_price=genome.fertilizer_maximum_buy_price,
        ),
        animals=animals,
        land=LandPlan(genome.target_quadrants, genome.minimum_cash_after_land,
                      genome.land_purchase_start_day, genome.land_purchase_last_day,
                      genome.minimum_productive_occupancy, genome.seed_budget_after_purchase),
        productive_hours_per_unit=genome.productive_hours_per_unit,
        persistent_task_bonus=genome.persistent_task_bonus,
        execution=ExecutionOptions(
            transport_priority_from_day=genome.transport_priority_from_day,
        ),
    )


def random_unified_genome_v2(rng: random.Random) -> UnifiedPolicyGenomeV2:
    values = asdict(BASELINE_UNIFIED_GENOME_V2)
    for crop in CROPS:
        values[f"{crop.lower()}_plots"] = rng.randint(0, 25)
    values.update({
        "crop_stop_day": rng.randint(14, 23), "harvest_age_offset": rng.randint(-2, 3),
        "target_geese": rng.randint(0, 8), "target_cows": rng.randint(0, 10), "target_sheep": rng.randint(0, 10),
        "animal_purchase_start_day": rng.randint(0, 10), "animal_purchase_last_day": rng.randint(8, 18),
        "animal_max_daily_purchase": rng.randint(1, 6), "animal_min_cash_after_purchase": rng.randrange(0, 3001, 250),
        "feed_reserve_days": rng.randint(1, 5), "max_hands": rng.randint(3, 12),
        "minimum_cash_after_hire": rng.randrange(300, 3001, 100), "operating_cash_reserve": rng.randrange(0, 3001, 100),
        "last_hiring_day": rng.randint(15, 29), "target_quadrants": rng.randint(1, 4),
        "minimum_cash_after_land": rng.randrange(0, 4001, 100), "land_purchase_start_day": rng.randint(0, 12),
        "land_purchase_last_day": rng.randint(12, 22), "minimum_productive_occupancy": round(rng.uniform(0.0, 0.9), 2),
        "seed_budget_after_purchase": rng.randrange(0, 2001, 100), "liquidate_day": rng.randint(22, 29),
        "shed_pressure_limit": rng.randint(30, 120), "impact_sorted": rng.choice((False, True)),
        "enable_fertilizer": rng.choice((False, True)), "fertilizer_max_stock": rng.randint(0, 6),
        "fertilizer_maximum_buy_price": rng.randint(40, 220), "executor_profile": rng.choice(tuple(EXECUTION_PROFILES)),
        "transport_priority_from_day": rng.randint(10, 25), "productive_hours_per_unit": rng.randint(10, 32),
        "persistent_task_bonus": rng.uniform(0.0, 100.0),
        "cash_to_hire_threshold": rng.choice((0, rng.randrange(500, 3001, 250))),
        "cash_to_land_threshold": rng.choice((0, rng.randrange(1_000, 4_001, 250))),
        "livestock_expansion_condition": rng.choice((0, rng.randrange(500, 3_501, 250))),
        "market_hold_condition": rng.choice((0.0, round(rng.uniform(0.65, 1.30), 2))),
        "town_demand_switch_threshold": rng.choice((0, rng.randint(7, 24))),
        "endgame_horizon": rng.choice((0, rng.randint(2, 8))),
        "workload_per_hand_limit": rng.choice((0, rng.randint(8, 36))),
    })
    for product in PRODUCTS:
        values[f"{product.lower()}_minimum_price_ratio"] = round(rng.uniform(0.0, 1.3), 2)
    for crop in CROPS:
        values[f"fertilize_{crop.lower()}"] = rng.choice((False, True))
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))


def mutate_unified_genome_v2(
    genome: UnifiedPolicyGenomeV2, rng: random.Random, rate: float = 0.18,
) -> UnifiedPolicyGenomeV2:
    """Local mixed-variable mutation for V2 neighbourhood exploration."""
    values = asdict(genome)
    steps = {
        **{f"{crop.lower()}_plots": 3 for crop in CROPS},
        "crop_stop_day": 1, "harvest_age_offset": 1,
        "target_geese": 1, "target_cows": 1, "target_sheep": 1,
        "animal_purchase_start_day": 1, "animal_purchase_last_day": 1,
        "animal_max_daily_purchase": 1, "animal_min_cash_after_purchase": 250,
        "feed_reserve_days": 1, "max_hands": 1,
        "minimum_cash_after_hire": 200, "operating_cash_reserve": 200,
        "last_hiring_day": 1, "target_quadrants": 1,
        "minimum_cash_after_land": 200, "land_purchase_start_day": 1,
        "land_purchase_last_day": 1, "minimum_productive_occupancy": 0.1,
        "seed_budget_after_purchase": 200, "liquidate_day": 1,
        "shed_pressure_limit": 10, "fertilizer_max_stock": 1,
        "fertilizer_maximum_buy_price": 20, "transport_priority_from_day": 1,
        "productive_hours_per_unit": 2, "persistent_task_bonus": 10.0,
        "cash_to_hire_threshold": 250, "cash_to_land_threshold": 250,
        "livestock_expansion_condition": 250, "market_hold_condition": 0.1,
        "town_demand_switch_threshold": 2, "endgame_horizon": 1,
        "workload_per_hand_limit": 2,
        **{f"{product.lower()}_minimum_price_ratio": 0.1 for product in PRODUCTS},
    }
    for name, step in steps.items():
        if rng.random() < rate:
            values[name] += step * rng.choice((-1, 1))
    for name, value in list(values.items()):
        if isinstance(value, bool) and rng.random() < rate:
            values[name] = not value
    if rng.random() < rate:
        values["executor_profile"] = rng.choice(tuple(EXECUTION_PROFILES))
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))


def migrate_v1_genome_to_v2(values: dict[str, object]) -> UnifiedPolicyGenomeV2:
    """Map one V1 genome to its documented V2-equivalent default behaviour."""
    execution_profile = "E0_local"
    if bool(values.get("global_task_scheduling")):
        execution_profile = "E1_deadline_reservation"
    if bool(values.get("transport_priority")) or bool(values.get("value_gated_chains")):
        execution_profile = "E2_transport_chain"
    minimum_ratio = float(values.get("minimum_price_ratio", 0.0))
    mapped: dict[str, int | float | bool | str] = {
        **asdict(BASELINE_UNIFIED_GENOME_V2),
        **{name: values[name] for name in (
            "wheat_plots", "carrot_plots", "tomato_plots", "strawberry_plots", "melon_plots",
            "crop_stop_day", "harvest_age_offset", "target_geese", "target_cows", "target_sheep",
            "animal_purchase_last_day", "feed_reserve_days", "max_hands", "minimum_cash_after_hire",
            "last_hiring_day", "target_quadrants", "minimum_cash_after_land", "land_purchase_start_day",
            "land_purchase_last_day", "liquidate_day", "shed_pressure_limit", "impact_sorted",
            "enable_fertilizer", "fertilizer_max_stock", "fertilizer_maximum_buy_price",
            "fertilize_wheat", "fertilize_carrot", "fertilize_tomato", "fertilize_strawberry",
            "fertilize_melon", "persistent_task_bonus",
        ) if name in values},
        "operating_cash_reserve": int(values.get("minimum_cash_after_hire", 0)),
        "animal_purchase_start_day": 0,
        "animal_max_daily_purchase": 12,
        "animal_min_cash_after_purchase": 0,
        "minimum_productive_occupancy": 0.0,
        "seed_budget_after_purchase": 0,
        "executor_profile": execution_profile,
        "transport_priority_from_day": 18,
        "productive_hours_per_unit": 20,
    }
    for product in PRODUCTS:
        mapped[f"{product.lower()}_minimum_price_ratio"] = minimum_ratio
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**mapped))


def genome_dict_v2(genome: UnifiedPolicyGenomeV2) -> dict[str, int | float | bool | str]:
    return asdict(repair_unified_genome_v2(genome))


def unified_genome_v2_from_dict(values: dict[str, object]) -> UnifiedPolicyGenomeV2:
    expected = {field.name for field in fields(UnifiedPolicyGenomeV2)}
    if not set(values) <= expected:
        raise ValueError("unified V2 genome schema mismatch")
    # Old V2 label banks intentionally remain usable as transfer sources. New
    # phase genes receive zero/compatibility defaults rather than pretending
    # that an absent historical field had a measured value.
    merged = asdict(BASELINE_UNIFIED_GENOME_V2)
    merged.update(values)
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**merged))
