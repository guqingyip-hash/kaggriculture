"""Generate and rank interpretable daily strategic candidates."""

from dataclasses import dataclass, replace
from typing import Iterable

from .board import crop_positions
from .economics import (
    ANIMAL_COSTS,
    BASE_PRODUCT_PRICES,
    LAND_PRICES,
    fibonacci_hire_cost,
)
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
    animal_plans,
)
from .state import AgentState


SEED_PRICES = {
    "WHEAT": 10, "CARROT": 20, "TOMATO": 50,
    "STRAWBERRY": 100, "MELON": 80,
}

# Measured mean own-score priors from matched frozen-champion evaluations,
# used to ground families whose analytic score is known to be miscalibrated.
# Provenance: baseline_v5 = execution V2.1 vs frozen notebooks, seeds
# 27000-27002 (reports/execution_v21_vs_champions_27000.json);
# livestock_annuity = post-R1-R7 run, same seeds
# (reports/livestock_annuity_vs_champions_27000_v3.json);
# v16_bootstrap_livestock = wheat-led finalist, seeds 34820-34829
# (reports/v16_bootstrap_features_34820.json). Refresh after any change to a
# family's policy or the shared execution layer.
FAMILY_MEASURED_PRIOR = {
    "baseline_v5": 24475.0,
    "livestock_annuity": 18278.0,
    "v16_bootstrap_livestock": 31189.0,
}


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
    seed_price = SEED_PRICES[crop]
    return CropPlan(
        crop,
        max(0, target),
        seed_price,
        facts.max_yield_day,
        max(0, 29 - facts.max_yield_day),
    )


def maintain_existing_crop_coverage(
    policy: FarmPolicy, state: AgentState,
) -> FarmPolicy:
    """Preserve water/harvest coverage for crops from a prior daily plan.

    The daily selector may choose a new investment portfolio, but a planted
    crop is a sunk commitment. If it is absent from today's policy,
    ``generate_tasks`` ignores it. Coverage plans have `last_planting_day=-1`,
    so this never buys or plants an unselected crop; it only keeps existing
    water and harvest work eligible.
    """
    represented = {plan.crop for plan in policy.crops}
    coverage: list[CropPlan] = []
    for crop, facts in CROP_ECONOMICS.items():
        existing = len(crop_positions(state.tiles, crop))
        if existing <= 0 or crop in represented:
            continue
        coverage.append(CropPlan(
            crop=crop,
            target_plots=existing,
            seed_price=SEED_PRICES[crop],
            harvest_age_days=facts.max_yield_day,
            last_planting_day=-1,
        ))
    return replace(policy, crops=policy.crops + tuple(coverage))


def adjust_harvest_ages(policy: FarmPolicy, offset: int) -> FarmPolicy:
    """Return a policy with a bounded harvest-timing experiment applied.

    Negative offsets harvest earlier and positive offsets wait longer.  The
    first-yield day is a hard lower bound, so an experiment cannot request an
    impossible pre-yield harvest.  Planting and all capital controls remain
    unchanged; this isolates harvest timing from the rest of the route.
    """
    if offset == 0:
        return policy
    adjusted = tuple(
        replace(
            plan,
            harvest_age_days=max(
                CROP_ECONOMICS[plan.crop].first_yield_day,
                plan.harvest_age_days + offset,
            ),
        )
        for plan in policy.crops
    )
    return replace(policy, crops=adjusted)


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


def livestock_annuity_policy(
    unlocked_shops: tuple[str, ...] | list[str],
) -> FarmPolicy:
    """Champion-blueprint mixed herd: COW+SHEEP annuity in PASTUREs.

    Herd composition reacts to Town: YARN_STORE pushes sheep, the milk
    shops push cows, otherwise the default 8C6S mix. Feed wheat is bought
    to keep roughly a three-day reserve per the champion blueprint.
    """
    shops = set(unlocked_shops)
    if "YARN_STORE" in shops:
        cows, sheep = 6, 10
    elif shops & {"PIZZA_SHOP", "ICE_CREAM_SHOP", "SMOOTHIE_SHOP"}:
        cows, sheep = 10, 4
    else:
        cows, sheep = 8, 6
    return FarmPolicy(
        crops=(
            CropPlan("WHEAT", 8, 10, 4, 20),
            CropPlan("MELON", 12, 80, 12, 17),
        ),
        max_hands_per_day=12,
        minimum_cash_after_hire=500,
        last_hiring_day=28,
        workload_based_hiring=False,
        selling=SellingPlan(
            minimum_price_ratio=0.0,
            liquidate_from_day=27,
            shed_pressure_limit=80,
            impact_sorted=True,
        ),
        animals=(
            AnimalPlan(
                "COW", "PASTURE", cows, 11,
                care=True, collect_fertilizer=True, buy_feed=True,
            ),
            AnimalPlan(
                "SHEEP", "PASTURE", sheep, 11,
                care=True, collect_fertilizer=True, buy_feed=True,
            ),
        ),
        land=LandPlan(
            target_quadrants=3,
            minimum_cash_after_purchase=500,
            earliest_purchase_day=2,
            last_purchase_day=18,
        ),
        operating_cash_reserve=800,
    )


def v16_bootstrap_livestock_policy(
    day: int,
    *,
    staged_cows: bool = True,
    target_quadrants: int = 3,
    diversified_crops: bool = True,
) -> FarmPolicy:
    """Small, staged herd inspired by the *observable* V16 opening.

    This is deliberately not a replay clone.  The frozen V16 trace shows a
    1C/1S start, followed by one additional cow on days 5--8, rather than an
    unaffordable full herd bought at once.  We express that as an ordinary
    policy so our normal market, task, and legality layers remain in charge.
    It is an experimental candidate only; the promoted baseline does not
    receive it unless a caller explicitly opts in.
    """
    normalized_day = max(0, int(day))
    cows = (
        1 + min(4, max(0, normalized_day - 4))
        if staged_cows else 1
    )
    crops = (
        CropPlan("WHEAT", 10, 10, 4, 24),
        CropPlan("MELON", 10, 80, 12, 17),
        CropPlan("STRAWBERRY", 6, 100, 10, 18),
    ) if diversified_crops else (
        CropPlan("WHEAT", 18, 10, 4, 24),
    )
    return FarmPolicy(
        crops=crops,
        # V16 starts with five hires, then grows labour only once its cash
        # loop has begun.  The market budget keeps the early hire count legal.
        max_hands_per_day=10,
        minimum_cash_after_hire=0,
        last_hiring_day=28,
        workload_based_hiring=False,
        selling=SellingPlan(
            minimum_price_ratio=0.0,
            liquidate_from_day=27,
            shed_pressure_limit=60,
            impact_sorted=True,
        ),
        animals=(
            AnimalPlan(
                "COW", "PASTURE", cows, 8,
                care=True, collect_fertilizer=True, buy_feed=True,
            ),
            AnimalPlan(
                "SHEEP", "PASTURE", 1, 8,
                care=True, collect_fertilizer=True, buy_feed=True,
            ),
        ),
        land=LandPlan(
            target_quadrants=max(1, min(4, int(target_quadrants))),
            minimum_cash_after_purchase=500,
            earliest_purchase_day=2,
            last_purchase_day=18,
        ),
        operating_cash_reserve=0,
        dynamic_crop_ranking=True,
    )


def _v16_bootstrap_candidate(
    state: AgentState, variant: str = "full",
) -> tuple[FarmPolicy, tuple[str, ...]]:
    variants = {
        "full": dict(staged_cows=True, target_quadrants=3,
                     diversified_crops=True),
        "no_cow_ramp": dict(staged_cows=False, target_quadrants=3,
                            diversified_crops=True),
        "one_quadrant": dict(staged_cows=True, target_quadrants=1,
                              diversified_crops=True),
        "wheat_only": dict(staged_cows=True, target_quadrants=3,
                           diversified_crops=False),
        "strawberry_milk": dict(staged_cows=True, target_quadrants=3,
                                 diversified_crops=True),
        "strawberry_no_cow": dict(staged_cows=True, target_quadrants=3,
                                   diversified_crops=True),
        "cow_no_strawberry": dict(staged_cows=True, target_quadrants=3,
                                   diversified_crops=True),
    }
    if variant not in variants:
        raise ValueError(f"unknown V16 bootstrap variant: {variant}")
    policy = v16_bootstrap_livestock_policy(state.day, **variants[variant])
    strawberry_crops = (
        CropPlan("WHEAT", 10, 10, 4, 24),
        CropPlan("STRAWBERRY", 12, 100, 10, 18),
    )
    if variant in {"strawberry_milk", "strawberry_no_cow"}:
        policy = replace(policy, crops=strawberry_crops)
    elif variant == "cow_no_strawberry":
        policy = replace(policy, crops=(
            CropPlan("WHEAT", 10, 10, 4, 24),
            CropPlan("MELON", 10, 80, 12, 17),
        ))
    if variant == "strawberry_no_cow":
        policy = replace(policy, animals=(
            AnimalPlan(
                "COW", "PASTURE", 0, 8,
                care=True, collect_fertilizer=True, buy_feed=True,
            ),
            AnimalPlan(
                "SHEEP", "PASTURE", 1, 8,
                care=True, collect_fertilizer=True, buy_feed=True,
            ),
        ))
    cows = next(plan.target_count for plan in policy.animals
                if plan.animal == "COW")
    return policy, (
        f"bootstrap ablation variant: {variant}",
        f"staged livestock bootstrap: {cows} COW + 1 SHEEP",
        "trace-derived schedule: add cows only after day-4 cashflow",
        "3-quadrant expansion after day 2 subject to cash gate",
    )


def _livestock_annuity_candidate(
    state: AgentState,
) -> tuple[FarmPolicy, tuple[str, ...]]:
    shops = state.unlocked_shops
    policy = livestock_annuity_policy(shops)
    herd = ", ".join(
        f"{plan.target_count} {plan.animal}" for plan in policy.animals
    )
    if "YARN_STORE" in shops:
        signal = "YARN_STORE → sheep-heavy herd"
    elif set(shops) & {"PIZZA_SHOP", "ICE_CREAM_SHOP", "SMOOTHIE_SHOP"}:
        signal = "milk shop → cow-heavy herd"
    else:
        signal = "no dairy/yarn shop signal → default herd"
    reasons = (
        f"livestock annuity herd: {herd}",
        signal,
    )
    return policy, reasons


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
    for plan in animal_plans(policy):
        if plan.target_count <= 0:
            continue
        product = {"GOOSE": "EGG", "COW": "MILK", "SHEEP": "WOOL"}[plan.animal]
        animal_units = max(0, evaluation_days - {
            "GOOSE": 4, "COW": 8, "SHEEP": 6
        }[plan.animal])
        care_multiplier = 1.8 if plan.care else 1.0
        product_revenue = (
            plan.target_count
            * animal_units
            * state.market_prices.get(product, MARKET_PARAMS[product][0])
            * care_multiplier
        )
        fertilizer_revenue = (
            plan.target_count * evaluation_days * 0.8
            * BASE_PRODUCT_PRICES["FERTILIZER"]
        )
        purchase_cost = plan.target_count * ANIMAL_COSTS[plan.animal]
        feed_cost = (
            plan.target_count * evaluation_days
            * BASE_PRODUCT_PRICES["WHEAT"]
        )
        animal_value += (
            product_revenue + fertilizer_revenue - purchase_cost - feed_cost
        )

    return (
        value + animal_value - hire_cost - land_cost
        - overload_penalty - idle_penalty - capital_penalty
    )


def generate_candidate_plans(
    state: AgentState,
    *,
    opponent_crops: dict[str, int] | None = None,
    allow_capital_conservative: bool = True,
    allow_livestock_annuity: bool = False,
    allow_v16_bootstrap: bool = False,
    v16_bootstrap_variant: str = "full",
) -> list[CandidatePlan]:
    """Generate diverse, legal policy candidates for the current day.

    ``livestock_annuity`` stays opt-in until offline evaluation justifies
    letting the production selector pick it over the promoted baseline.
    """
    opponent = opponent_crops or {}
    candidates: list[tuple[str, FarmPolicy, tuple[str, ...]]] = [
        ("baseline_v5", ECONOMIC_V5, ("promoted deterministic baseline",)),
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
        (
            # The champions hold inventory and sell into strength (measured:
            # milk sold at 1.6-1.8x base, strawberry at 1.75x base); the
            # baseline's 0.0 ratio dumps daily at any price. This family is
            # the V5 portfolio with holding + impact-sorted selling.
            "market_storage",
            replace(
                ECONOMIC_V5,
                selling=SellingPlan(
                    minimum_price_ratio=1.15,
                    liquidate_from_day=27,
                    shed_pressure_limit=80,
                    impact_sorted=True,
                ),
            ),
            ("hold inventory below 115% of base price; impact-sorted sells",),
        ),
    ]
    if allow_capital_conservative:
        candidates.append((
            "capital_conservative",
            replace(
                ECONOMIC_V5,
                max_hands_per_day=4,
                land=replace(ECONOMIC_V5.land, target_quadrants=1),
                operating_cash_reserve=1800,
            ),
            ("preserve cash and avoid early idle labour",),
        ))
    town_policy, town_reasons = _town_candidate(state)
    scarcity_policy, scarcity_reasons = _scarcity_candidate(state)
    hedge_policy, hedge_reasons = _opponent_hedge(opponent)
    candidates.extend([
        ("town_demand", town_policy, town_reasons),
        ("market_scarcity", scarcity_policy, scarcity_reasons),
        ("opponent_hedge", hedge_policy, hedge_reasons),
    ])
    if allow_livestock_annuity:
        annuity_policy, annuity_reasons = _livestock_annuity_candidate(state)
        candidates.append(
            ("livestock_annuity", annuity_policy, annuity_reasons)
        )
    if allow_v16_bootstrap:
        bootstrap_policy, bootstrap_reasons = _v16_bootstrap_candidate(
            state, v16_bootstrap_variant,
        )
        candidates.append(
            ("v16_bootstrap_livestock", bootstrap_policy, bootstrap_reasons)
        )

    result = []
    for name, policy, reasons in candidates:
        analytic = score_policy(policy, state, opponent_crops=opponent)
        rollout = score_policy(
            policy, state, opponent_crops=opponent, horizon_days=5
        )
        # Families with matched-evaluation measurements against the frozen
        # champions carry a measured prior: the analytic score is
        # state-dependent but anti-correlated with realized margin across
        # families (livestock_annuity scores 66k analytically and ~18k
        # measured; v16_bootstrap scores 5.9k analytically and ~31k
        # measured). The prior dominates; the analytic term only tie-breaks
        # state-dependent variation within a family.
        prior = FAMILY_MEASURED_PRIOR.get(name)
        if prior is not None:
            total = prior + 0.02 * (0.65 * analytic + 0.35 * rollout)
        else:
            total = 0.65 * analytic + 0.35 * rollout
        result.append(CandidatePlan(
            name=name,
            policy=policy,
            analytic_score=analytic,
            rollout_score=rollout,
            total_score=total,
            reasons=reasons,
        ))
    return sorted(result, key=lambda plan: plan.total_score, reverse=True)


def select_candidate_plan(plans: Iterable[CandidatePlan]) -> CandidatePlan:
    plans = list(plans)
    if not plans:
        raise ValueError("at least one candidate plan is required")
    return max(plans, key=lambda plan: plan.total_score)
