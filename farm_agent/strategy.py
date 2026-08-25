"""Generate and rank interpretable daily strategic candidates."""

from dataclasses import dataclass, replace
from typing import Iterable

from .board import crop_positions
from .economics import LAND_PRICES, fibonacci_hire_cost
from .economy_model import (
    CROP_ECONOMICS,
    MARKET_PARAMS,
    SHOP_PRODUCTS,
    expected_crop_units,
    forecast_price,
    projected_crop_profit,
    town_demand_per_day,
)
from .models import (
    AnimalPlan,
    CropPlan,
    ECONOMIC_V5,
    FarmPolicy,
    LandPlan,
    SellingPlan,
)
from .state import AgentState


@dataclass(frozen=True)
class CandidatePlan:
    name: str
    policy: FarmPolicy
    analytic_score: float
    rollout_score: float
    total_score: float
    reasons: tuple[str, ...] = ()


def _crop_plan(crop: str, target: int) -> CropPlan:
    facts = CROP_ECONOMICS[crop]
    seed_price = {
        "WHEAT": 10, "CARROT": 20, "TOMATO": 50,
        "STRAWBERRY": 100, "MELON": 80,
    }[crop]
    return CropPlan(
        crop,
        max(0, target),
        seed_price,
        facts.max_yield_day,
        max(0, 29 - facts.max_yield_day),
    )


def _portfolio(
    targets: dict[str, int],
    *,
    hands: int = 8,
    quadrants: int = 2,
    reserve: int = 1500,
    selling_ratio: float = 0.0,
    animal: AnimalPlan | None = None,
    ordering: tuple[str, ...] | list[str] | None = None,
) -> FarmPolicy:
    ordering = ordering or (
        "MELON", "TOMATO", "STRAWBERRY", "CARROT", "WHEAT"
    )
    return FarmPolicy(
        crops=tuple(_crop_plan(crop, targets[crop])
                    for crop in ordering if targets.get(crop, 0) > 0),
        max_hands_per_day=hands,
        minimum_cash_after_hire=min(1200, reserve),
        last_hiring_day=28,
        selling=SellingPlan(selling_ratio, 27, 80),
        animal=animal or AnimalPlan(),
        land=LandPlan(quadrants, reserve, 0, 18),
        operating_cash_reserve=reserve,
        dynamic_crop_ranking=True,
    )


def _town_candidate(state: AgentState) -> tuple[FarmPolicy, tuple[str, ...]]:
    demand = town_demand_per_day(state.unlocked_shops)
    crop_targets = {"MELON": 12, "TOMATO": 6, "STRAWBERRY": 6}
    for crop in ("WHEAT", "CARROT", "TOMATO", "STRAWBERRY"):
        crop_targets[crop] = crop_targets.get(crop, 0) + min(
            12, demand.get(crop, 0) // 2
        )
    product_to_animal = {
        "EGG": ("GOOSE", "COOP"),
        "MILK": ("COW", "PASTURE"),
        "WOOL": ("SHEEP", "PASTURE"),
    }
    animal_product = max(
        product_to_animal,
        key=lambda product: demand.get(product, 0),
    )
    animal = AnimalPlan()
    if demand.get(animal_product, 0) > 1:
        animal_name, structure = product_to_animal[animal_product]
        animal = AnimalPlan(animal_name, structure, 2, 16)
        crop_targets["WHEAT"] = max(6, crop_targets.get("WHEAT", 0))
    reasons = (
        "Town demand: " + ", ".join(state.unlocked_shops or ("center-only",)),
        f"highest animal-product demand: {animal_product}",
    )
    return _portfolio(crop_targets, animal=animal), reasons


def _scarcity_candidate(state: AgentState) -> tuple[FarmPolicy, tuple[str, ...]]:
    crops = ("WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON")
    ratios = {
        crop: state.market_prices.get(crop, MARKET_PARAMS[crop][0])
        / MARKET_PARAMS[crop][0]
        for crop in crops
    }
    ranked = sorted(crops, key=ratios.get, reverse=True)
    targets = {ranked[0]: 18, ranked[1]: 12, ranked[2]: 8}
    return _portfolio(targets, ordering=ranked), (
        "scarcity ranking: " + " > ".join(ranked),
    )


def _opponent_hedge(
    opponent_crops: dict[str, int],
) -> tuple[FarmPolicy, tuple[str, ...]]:
    targets = {"MELON": 20, "TOMATO": 10, "STRAWBERRY": 10}
    crowded = [
        crop for crop, count in opponent_crops.items()
        if count >= 10 and crop in targets
    ]
    for crop in crowded:
        reduction = min(8, opponent_crops[crop] // 2)
        targets[crop] = max(4, targets[crop] - reduction)
    targets["CARROT"] = 4 * len(crowded)
    return _portfolio(targets), (
        "reduced crowded crops: " + (", ".join(crowded) or "none"),
    )


def _daily_hire_cost(hands: int) -> int:
    return sum(fibonacci_hire_cost(index) for index in range(max(0, hands)))


def score_policy(
    policy: FarmPolicy,
    state: AgentState,
    *,
    opponent_crops: dict[str, int] | None = None,
    horizon_days: int | None = None,
) -> float:
    """Score one plan with cash, labour, land, market, Town, and crowding."""
    opponent = opponent_crops or {}
    remaining_days = max(0, 30 - state.day)
    evaluation_days = min(remaining_days, horizon_days or remaining_days)
    value = 0.0
    seed_cost = 0.0
    labour_tasks = 0
    for crop_plan in policy.crops:
        existing = len(crop_positions(state.tiles, crop_plan.crop))
        deficit = max(0, crop_plan.target_plots - existing)
        units_per_plot = expected_crop_units(crop_plan.crop, evaluation_days)
        own_supply = deficit * units_per_plot
        opponent_supply = int(opponent.get(crop_plan.crop, 0)) * max(
            1, units_per_plot // 2
        )
        inventory = int(state.market_inventory.get(crop_plan.crop, 10000))
        future_price = forecast_price(
            crop_plan.crop,
            current_inventory=inventory,
            horizon_days=evaluation_days,
            unlocked_shops=state.unlocked_shops,
            own_supply=own_supply,
            opponent_supply=opponent_supply,
        )
        value += deficit * projected_crop_profit(
            crop_plan,
            current_price=future_price,
            remaining_days=evaluation_days,
            opponent_plots=int(opponent.get(crop_plan.crop, 0)),
        )
        seed_cost += deficit * crop_plan.seed_price
        labour_tasks += existing * evaluation_days + deficit * (
            3 + evaluation_days
        )

    desired_extra_land = max(
        0, policy.land.target_quadrants - len(state.unlocked_quadrants)
    )
    land_start = max(0, len(state.unlocked_quadrants) - 1)
    land_cost = sum(
        LAND_PRICES[index]
        for index in range(
            land_start, min(len(LAND_PRICES), land_start + desired_extra_land)
        )
    )
    hire_days = min(evaluation_days, max(0, policy.last_hiring_day - state.day + 1))
    hire_cost = _daily_hire_cost(policy.max_hands_per_day) * hire_days
    capacity = (policy.max_hands_per_day + 1) * 20 * max(1, evaluation_days)
    overload_penalty = max(0, labour_tasks - capacity) * 8
    idle_penalty = max(0, capacity - labour_tasks) * 0.15
    required_cash = seed_cost + land_cost + policy.operating_cash_reserve
    capital_penalty = max(0.0, required_cash - state.money) * 1.5

    animal_value = 0.0
    if policy.animal.target_count > 0:
        product = {
            "GOOSE": "EGG", "COW": "MILK", "SHEEP": "WOOL"
        }[policy.animal.animal]
        animal_units = max(0, evaluation_days - {
            "GOOSE": 4, "COW": 8, "SHEEP": 6
        }[policy.animal.animal])
        animal_value = (
            policy.animal.target_count
            * animal_units
            * state.market_prices.get(product, MARKET_PARAMS[product][0])
        )

    return (
        value + animal_value - hire_cost - land_cost
        - overload_penalty - idle_penalty - capital_penalty
    )


def generate_candidate_plans(
    state: AgentState,
    *,
    opponent_crops: dict[str, int] | None = None,
) -> list[CandidatePlan]:
    """Generate diverse, legal policy candidates for the current day."""
    opponent = opponent_crops or {}
    candidates: list[tuple[str, FarmPolicy, tuple[str, ...]]] = [
        ("baseline_v5", ECONOMIC_V5, ("promoted deterministic baseline",)),
        (
            "capital_conservative",
            replace(
                ECONOMIC_V5,
                max_hands_per_day=4,
                land=replace(ECONOMIC_V5.land, target_quadrants=1),
                operating_cash_reserve=1800,
            ),
            ("preserve cash and avoid early idle labour",),
        ),
        (
            "land_expansion",
            replace(
                ECONOMIC_V5,
                land=replace(ECONOMIC_V5.land, target_quadrants=3),
            ),
            ("buy SW only if projected portfolio can use it",),
        ),
        (
            "endgame_liquidation",
            replace(
                ECONOMIC_V5,
                crops=tuple(
                    replace(plan, last_planting_day=min(plan.last_planting_day, 20))
                    for plan in ECONOMIC_V5.crops
                ),
                selling=replace(ECONOMIC_V5.selling, minimum_price_ratio=0.0),
            ),
            ("short planting window and guaranteed liquidation",),
        ),
    ]
    town_policy, town_reasons = _town_candidate(state)
    scarcity_policy, scarcity_reasons = _scarcity_candidate(state)
    hedge_policy, hedge_reasons = _opponent_hedge(opponent)
    candidates.extend([
        ("town_demand", town_policy, town_reasons),
        ("market_scarcity", scarcity_policy, scarcity_reasons),
        ("opponent_hedge", hedge_policy, hedge_reasons),
    ])

    result = []
    for name, policy, reasons in candidates:
        analytic = score_policy(policy, state, opponent_crops=opponent)
        rollout = score_policy(
            policy, state, opponent_crops=opponent, horizon_days=5
        )
        result.append(CandidatePlan(
            name=name,
            policy=policy,
            analytic_score=analytic,
            rollout_score=rollout,
            total_score=0.65 * analytic + 0.35 * rollout,
            reasons=reasons,
        ))
    return sorted(result, key=lambda plan: plan.total_score, reverse=True)


def select_candidate_plan(plans: Iterable[CandidatePlan]) -> CandidatePlan:
    plans = list(plans)
    if not plans:
        raise ValueError("at least one candidate plan is required")
    return max(plans, key=lambda plan: plan.total_score)
