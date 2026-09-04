"""Searchable V4 macro programs: bounded routes, stages and public-state rules."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import math
import operator
import random
from typing import Any, Mapping

from .state import AgentState
from .economy_model import MARKET_PARAMS
from .unified_genome_v2 import (
    ANIMALS, BASELINE_UNIFIED_GENOME_V2, CROPS, PRODUCTS,
    UnifiedPolicyGenomeV2, repair_unified_genome_v2,
)


MACRO_V4_SCHEMA_VERSION = "macro_v4"
ROUTE_COUNT = 4
STAGE_NAMES = (
    "bootstrap", "capacity_setup", "livestock_setup",
    "compound_growth", "liquidation",
)
RULE_FEATURES = (
    "day", "hour", "cash", "hand_count", "unlocked_quadrants",
    "empty_tile_count", "crop_count", "animal_count", "shed_quantity",
    "market_price_ratio", "market_inventory", "town_shop_count",
    "opponent_crop_count", "opponent_animal_count",
)
RULE_OPERATORS = ("<", "<=", ">", ">=", "==")
RULE_COMBINERS = ("AND", "OR")
SELLING_MODES = ("immediate", "price_gate", "capacity_gate", "liquidate")


@dataclass(frozen=True)
class PredicateGene:
    feature: str = "day"
    key: str = ""
    operator: str = ">="
    threshold: float = 0.0


@dataclass(frozen=True)
class RuleGene:
    enabled: bool = False
    left: PredicateGene = PredicateGene()
    combiner: str = "AND"
    right: PredicateGene = PredicateGene()
    use_right: bool = False


@dataclass(frozen=True)
class StageGene:
    name: str
    enabled: bool
    minimum_day: int
    maximum_day: int
    minimum_commitment_hours: int
    entry_rule: RuleGene
    exit_rule: RuleGene
    fallback_stage: int
    cash_reserve: int
    hire_target: int
    hire_daily_limit: int
    land_target: int
    land_purchase_budget: int
    crop_targets: tuple[int, ...]
    animal_targets: tuple[int, ...]
    fertilizer_target_stock: int
    feed_reserve_days: int
    selling_mode: str
    minimum_price_ratios: tuple[float, ...]
    shed_pressure_limit: int
    transport_trigger: int


@dataclass(frozen=True)
class RouteGenome:
    route_id: str
    stages: tuple[StageGene, ...]


@dataclass(frozen=True)
class RouteGateGene:
    enabled: bool = False
    rules: tuple[RuleGene, ...] = ()
    route_indices: tuple[int, ...] = ()
    hysteresis_hours: int = 6


@dataclass(frozen=True)
class MacroGenomeV4:
    routes: tuple[RouteGenome, ...]
    active_route_count: int = 1
    route_gate: RouteGateGene = RouteGateGene()
    mechanism_source: str = "native_v4"


_OPS = {
    "<": operator.lt, "<=": operator.le, ">": operator.gt,
    ">=": operator.ge, "==": operator.eq,
}


def public_features(
    state: AgentState, *, opponent: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build only legal public features; missing keyed values resolve to zero."""
    crops = {crop: 0 for crop in CROPS}
    animals = {animal: 0 for animal, _structure, _field in ANIMALS}
    empty = 0
    for row in state.tiles:
        for tile in row:
            if tile is None:
                empty += 1
            elif isinstance(tile, dict) and tile.get("kind") == "PLANT":
                crop = str(tile.get("crop", ""))
                crops[crop] = crops.get(crop, 0) + 1
            elif isinstance(tile, dict) and tile.get("animal"):
                animal = str(tile["animal"])
                animals[animal] = animals.get(animal, 0) + 1
    baseline_prices = {product: max(1, int(MARKET_PARAMS[product][0])) for product in PRODUCTS}
    opponent = opponent or {}
    return {
        "day": state.day,
        "hour": state.hour,
        "cash": state.money,
        "hand_count": max(0, len(state.positions) - 1),
        "unlocked_quadrants": len(state.unlocked_quadrants),
        "empty_tile_count": empty,
        "crop_count": crops,
        "animal_count": animals,
        "shed_quantity": dict(state.shed),
        "market_price_ratio": {product: float(state.market_prices.get(product, 0)) / price for product, price in baseline_prices.items()},
        "market_inventory": dict(state.market_inventory),
        "town_shop_count": {name: state.unlocked_shops.count(name) for name in set(state.unlocked_shops)},
        "opponent_crop_count": dict(opponent.get("crops", {})),
        "opponent_animal_count": dict(opponent.get("animals", {})),
    }


def evaluate_predicate(predicate: PredicateGene, features: Mapping[str, Any]) -> bool:
    value: Any = features.get(predicate.feature, 0)
    if isinstance(value, Mapping):
        value = value.get(predicate.key, 0)
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = 0.0
    return bool(_OPS[predicate.operator](number, predicate.threshold))


def evaluate_rule(rule: RuleGene, features: Mapping[str, Any]) -> bool:
    if not rule.enabled:
        return True
    left = evaluate_predicate(rule.left, features)
    if not rule.use_right:
        return left
    right = evaluate_predicate(rule.right, features)
    return left and right if rule.combiner == "AND" else left or right


def _clamp(value: float, low: float, high: float) -> float:
    if not math.isfinite(float(value)):
        raise ValueError("V4 genome contains a non-finite number")
    return max(low, min(high, float(value)))


def repair_predicate(value: PredicateGene) -> PredicateGene:
    if value.feature not in RULE_FEATURES:
        raise ValueError(f"unknown rule feature: {value.feature}")
    if value.operator not in RULE_OPERATORS:
        raise ValueError(f"unknown rule operator: {value.operator}")
    return replace(value, key=str(value.key), threshold=_clamp(value.threshold, -1_000_000, 1_000_000))


def repair_rule(value: RuleGene) -> RuleGene:
    if value.combiner not in RULE_COMBINERS:
        raise ValueError(f"unknown rule combiner: {value.combiner}")
    return replace(value, left=repair_predicate(value.left), right=repair_predicate(value.right))


def repair_stage(value: StageGene, index: int) -> StageGene:
    name = STAGE_NAMES[index]
    crops = tuple(int(_clamp(v, 0, 100)) for v in value.crop_targets[:len(CROPS)])
    animals = tuple(int(_clamp(v, 0, 20)) for v in value.animal_targets[:3])
    prices = tuple(_clamp(v, 0, 2) for v in value.minimum_price_ratios[:len(PRODUCTS)])
    if len(crops) != len(CROPS) or len(animals) != 3 or len(prices) != len(PRODUCTS):
        raise ValueError("stage vector width does not match the V4 schema")
    if value.selling_mode not in SELLING_MODES:
        raise ValueError(f"unknown selling mode: {value.selling_mode}")
    return replace(
        value, name=name,
        minimum_day=int(_clamp(value.minimum_day, 0, 29)),
        maximum_day=int(_clamp(value.maximum_day, 0, 29)),
        minimum_commitment_hours=int(_clamp(value.minimum_commitment_hours, 0, 240)),
        entry_rule=repair_rule(value.entry_rule), exit_rule=repair_rule(value.exit_rule),
        fallback_stage=int(_clamp(value.fallback_stage, 0, index)),
        cash_reserve=int(_clamp(value.cash_reserve, 0, 30_000)),
        hire_target=int(_clamp(value.hire_target, 0, 20)),
        hire_daily_limit=int(_clamp(value.hire_daily_limit, 0, 20)),
        land_target=int(_clamp(value.land_target, 1, 4)),
        land_purchase_budget=int(_clamp(value.land_purchase_budget, 0, 30_000)),
        crop_targets=crops, animal_targets=animals,
        fertilizer_target_stock=int(_clamp(value.fertilizer_target_stock, 0, 50)),
        feed_reserve_days=int(_clamp(value.feed_reserve_days, 0, 10)),
        minimum_price_ratios=prices,
        shed_pressure_limit=int(_clamp(value.shed_pressure_limit, 1, 500)),
        transport_trigger=int(_clamp(value.transport_trigger, 0, 20_000)),
    )


def repair_route(route: RouteGenome, route_index: int) -> RouteGenome:
    if len(route.stages) != len(STAGE_NAMES):
        raise ValueError("every V4 route must contain exactly five stages")
    repaired = [repair_stage(stage, index) for index, stage in enumerate(route.stages)]
    previous_day = 0
    for index, stage in enumerate(repaired):
        minimum = max(previous_day, stage.minimum_day)
        maximum = max(minimum, stage.maximum_day)
        if index == len(repaired) - 1:
            maximum = 29
        repaired[index] = replace(stage, minimum_day=minimum, maximum_day=maximum)
        previous_day = minimum
    repaired[0] = replace(repaired[0], enabled=True, minimum_day=0)
    repaired[-1] = replace(repaired[-1], enabled=True, maximum_day=29)
    return RouteGenome(route_id=route.route_id or f"route_{route_index}", stages=tuple(repaired))


def repair_macro_genome_v4(genome: MacroGenomeV4) -> MacroGenomeV4:
    if len(genome.routes) != ROUTE_COUNT:
        raise ValueError("MacroGenomeV4 must contain exactly four route slots")
    active = int(_clamp(genome.active_route_count, 1, ROUTE_COUNT))
    gate = genome.route_gate
    if len(gate.rules) != len(gate.route_indices):
        raise ValueError("route gate rules and route indices must have equal length")
    indices = tuple(int(_clamp(v, 0, active - 1)) for v in gate.route_indices)
    return replace(
        genome,
        routes=tuple(repair_route(route, i) for i, route in enumerate(genome.routes)),
        active_route_count=active,
        route_gate=replace(
            gate, enabled=bool(gate.enabled and active > 1),
            rules=tuple(repair_rule(rule) for rule in gate.rules),
            route_indices=indices,
            hysteresis_hours=int(_clamp(gate.hysteresis_hours, 1, 168)),
        ),
        mechanism_source=str(genome.mechanism_source),
    )


def _stage(
    name: str, start: int, end: int, source: UnifiedPolicyGenomeV2,
    *, enabled: bool = True,
) -> StageGene:
    crop_targets = tuple(getattr(source, f"{crop.lower()}_plots") for crop in CROPS)
    animal_targets = tuple(getattr(source, field) for _animal, _structure, field in ANIMALS)
    ratios = tuple(getattr(source, f"{product.lower()}_minimum_price_ratio") for product in PRODUCTS)
    return StageGene(
        name=name, enabled=enabled, minimum_day=start, maximum_day=end,
        minimum_commitment_hours=24 if name not in {"bootstrap", "liquidation"} else 0,
        entry_rule=RuleGene(), exit_rule=RuleGene(), fallback_stage=max(0, STAGE_NAMES.index(name) - 1),
        cash_reserve=source.operating_cash_reserve,
        hire_target=source.max_hands, hire_daily_limit=source.max_hands,
        land_target=source.target_quadrants,
        land_purchase_budget=max(0, 30_000 - source.minimum_cash_after_land),
        crop_targets=crop_targets,
        animal_targets=animal_targets,
        fertilizer_target_stock=source.fertilizer_max_stock,
        feed_reserve_days=source.feed_reserve_days,
        selling_mode="liquidate" if name == "liquidation" else "price_gate",
        minimum_price_ratios=ratios,
        shed_pressure_limit=1 if name == "liquidation" else source.shed_pressure_limit,
        transport_trigger=0 if name == "liquidation" else 100,
    )


def migrate_v2_to_v4(
    source: UnifiedPolicyGenomeV2, *, mechanism_source: str = "v2_migration",
) -> MacroGenomeV4:
    source = repair_unified_genome_v2(source)
    liquidate = min(29, max(20, source.liquidate_day))
    starts = (0, 3, max(4, source.animal_purchase_start_day), max(8, source.animal_purchase_last_day + 1), liquidate)
    ends = (starts[1] - 1, starts[2] - 1, starts[3] - 1, liquidate - 1, 29)
    stages = tuple(_stage(name, start, max(start, end), source) for name, start, end in zip(STAGE_NAMES, starts, ends))
    primary = RouteGenome("primary", stages)
    disabled = tuple(replace(stage, enabled=False) for stage in stages)
    routes = (primary, *(RouteGenome(f"optional_{i}", disabled) for i in range(1, ROUTE_COUNT)))
    return repair_macro_genome_v4(MacroGenomeV4(tuple(routes), 1, RouteGateGene(), mechanism_source))


BASELINE_MACRO_GENOME_V4 = migrate_v2_to_v4(BASELINE_UNIFIED_GENOME_V2)


def macro_genome_v4_from_dict(data: Mapping[str, Any]) -> MacroGenomeV4:
    if set(data) != {"routes", "active_route_count", "route_gate", "mechanism_source"}:
        raise ValueError("MacroGenomeV4 schema mismatch")
    def predicate(row: Mapping[str, Any]) -> PredicateGene:
        return PredicateGene(**row)
    def rule(row: Mapping[str, Any]) -> RuleGene:
        return RuleGene(
            enabled=bool(row["enabled"]), left=predicate(row["left"]),
            combiner=str(row["combiner"]), right=predicate(row["right"]),
            use_right=bool(row["use_right"]),
        )
    routes = []
    for route_row in data["routes"]:
        stages = []
        for row in route_row["stages"]:
            values = dict(row)
            values["entry_rule"] = rule(values["entry_rule"])
            values["exit_rule"] = rule(values["exit_rule"])
            values["crop_targets"] = tuple(values["crop_targets"])
            values["animal_targets"] = tuple(values["animal_targets"])
            values["minimum_price_ratios"] = tuple(values["minimum_price_ratios"])
            stages.append(StageGene(**values))
        routes.append(RouteGenome(str(route_row["route_id"]), tuple(stages)))
    gate_row = data["route_gate"]
    gate = RouteGateGene(
        enabled=bool(gate_row["enabled"]),
        rules=tuple(rule(row) for row in gate_row["rules"]),
        route_indices=tuple(gate_row["route_indices"]),
        hysteresis_hours=int(gate_row["hysteresis_hours"]),
    )
    return repair_macro_genome_v4(MacroGenomeV4(tuple(routes), int(data["active_route_count"]), gate, str(data["mechanism_source"])))


def random_macro_genome_v4(rng: random.Random) -> MacroGenomeV4:
    """Broad single-route initialization; optional route slots remain dormant."""
    base = migrate_v2_to_v4(BASELINE_UNIFIED_GENOME_V2, mechanism_source="v4_random")
    stages = []
    for index, stage in enumerate(base.routes[0].stages):
        stages.append(replace(
            stage,
            minimum_day=(0 if index == 0 else rng.randint(max(1, index * 3), min(25, index * 6 + 5))),
            hire_target=rng.randint(2, 14), land_target=rng.randint(1, 4),
            cash_reserve=rng.randint(200, 5000),
            crop_targets=tuple(rng.randint(0, 30) for _ in CROPS),
            animal_targets=tuple(rng.randint(0, 12) for _ in range(3)),
            fertilizer_target_stock=rng.randint(0, 12), feed_reserve_days=rng.randint(0, 6),
            selling_mode=rng.choice(SELLING_MODES),
            minimum_price_ratios=tuple(round(rng.uniform(0.0, 1.4), 2) for _ in PRODUCTS),
            transport_trigger=rng.randint(0, 1000),
        ))
    routes = (RouteGenome("primary", tuple(stages)), *base.routes[1:])
    return repair_macro_genome_v4(replace(base, routes=routes))


def mutate_macro_genome_v4(genome: MacroGenomeV4, rng: random.Random, rate: float = 0.15) -> MacroGenomeV4:
    genome = repair_macro_genome_v4(genome)
    routes = []
    for route_index, route in enumerate(genome.routes):
        if route_index >= genome.active_route_count:
            routes.append(route)
            continue
        stages = []
        for stage in route.stages:
            values = asdict(stage)
            for key, step in {
                "minimum_day": 1, "maximum_day": 1, "minimum_commitment_hours": 12,
                "cash_reserve": 300, "hire_target": 1, "hire_daily_limit": 1,
                "land_target": 1, "land_purchase_budget": 500,
                "fertilizer_target_stock": 1, "feed_reserve_days": 1,
                "shed_pressure_limit": 10, "transport_trigger": 100,
            }.items():
                if rng.random() < rate:
                    values[key] += rng.choice((-step, step))
            for key, step in (("crop_targets", 3), ("animal_targets", 1)):
                values[key] = tuple(v + rng.choice((-step, step)) if rng.random() < rate else v for v in values[key])
            values["minimum_price_ratios"] = tuple(
                v + rng.choice((-0.1, 0.1)) if rng.random() < rate else v
                for v in values["minimum_price_ratios"]
            )
            if rng.random() < rate:
                values["selling_mode"] = rng.choice(SELLING_MODES)
            values["entry_rule"] = stage.entry_rule
            values["exit_rule"] = stage.exit_rule
            stages.append(StageGene(**values))
        routes.append(RouteGenome(route.route_id, tuple(stages)))
    return repair_macro_genome_v4(replace(genome, routes=tuple(routes)))


def crossover_macro_genome_v4(first: MacroGenomeV4, second: MacroGenomeV4, rng: random.Random) -> MacroGenomeV4:
    first, second = repair_macro_genome_v4(first), repair_macro_genome_v4(second)
    routes = []
    for left_route, right_route in zip(first.routes, second.routes):
        stages = tuple(
            left if rng.random() < 0.5 else right
            for left, right in zip(left_route.stages, right_route.stages)
        )
        routes.append(RouteGenome(left_route.route_id, stages))
    return repair_macro_genome_v4(MacroGenomeV4(
        routes=tuple(routes), active_route_count=first.active_route_count,
        route_gate=first.route_gate, mechanism_source=f"cross:{first.mechanism_source}+{second.mechanism_source}",
    ))


def as_json_dict(genome: MacroGenomeV4) -> dict[str, Any]:
    return asdict(repair_macro_genome_v4(genome))
