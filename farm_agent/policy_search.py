"""Constrained offline search space for an Optimization Agent.

It is not imported by ``main.py``.  The module supplies an interpretable EA
genome and a fast mechanism-based prescreener; it never claims the proxy is a
trained surrogate or a leaderboard result.
"""

from dataclasses import asdict, dataclass
import random

from .economics import LAND_PRICES, fibonacci_hire_cost
from .economy_model import CROP_ECONOMICS, MARKET_PARAMS, forecast_price, projected_crop_profit
from .models import CropPlan, ExecutionOptions, FarmPolicy, LandPlan, SellingPlan

SEASON_LAST_DAY = 29
PREMIUM_CROPS = ("MELON", "TOMATO", "STRAWBERRY")
SEED_PRICES = {"MELON": 80, "TOMATO": 50, "STRAWBERRY": 100}


@dataclass(frozen=True)
class SearchContext:
    """Only decision-time public/private values used by the offline proxy."""

    day: int = 0
    money: float = 3000.0
    unlocked_quadrants: int = 1
    market_prices: tuple[tuple[str, int], ...] = ()
    market_inventory: tuple[tuple[str, int], ...] = ()
    opponent_crops: tuple[tuple[str, int], ...] = ()
    town_shops: tuple[str, ...] = ()

    @property
    def prices(self) -> dict[str, int]:
        return dict(self.market_prices)

    @property
    def inventory(self) -> dict[str, int]:
        return dict(self.market_inventory)

    @property
    def opponent(self) -> dict[str, int]:
        return dict(self.opponent_crops)


@dataclass(frozen=True)
class PolicyGenome:
    """Execution, recovery, market, labour, and expansion controls."""

    melon_plots: int
    tomato_plots: int
    strawberry_plots: int
    max_hands: int
    operating_cash_reserve: int
    target_quadrants: int
    liquidate_day: int
    shed_pressure_limit: int
    minimum_price_ratio: float
    transport_priority_from_day: int


BASELINE_GENOME = PolicyGenome(
    20, 10, 10, 8, 1500, 2, 27, 80, 0.0, 30
)


def _clamp(value: int | float, low: int | float, high: int | float):
    return max(low, min(high, value))


def _plan(crop: str, plots: int) -> CropPlan:
    facts = CROP_ECONOMICS[crop]
    return CropPlan(crop, plots, SEED_PRICES[crop], facts.max_yield_day,
                    SEASON_LAST_DAY - facts.max_yield_day)


def repair(genome: PolicyGenome) -> PolicyGenome:
    """Enforce board capacity, season feasibility, and declared bounds."""
    quadrants = int(_clamp(genome.target_quadrants, 1, 4))
    capacity = quadrants * 25
    plots = {
        crop: int(_clamp(getattr(genome, f"{crop.lower()}_plots"), 0, capacity))
        for crop in PREMIUM_CROPS
    }
    while sum(plots.values()) > capacity:
        plots[max(plots, key=plots.get)] -= 1
    return PolicyGenome(
        plots["MELON"], plots["TOMATO"], plots["STRAWBERRY"],
        int(_clamp(genome.max_hands, 0, 10)),
        int(_clamp(genome.operating_cash_reserve, 0, 5000)), quadrants,
        int(_clamp(genome.liquidate_day, 20, 29)),
        int(_clamp(genome.shed_pressure_limit, 20, 100)),
        round(float(_clamp(genome.minimum_price_ratio, 0.0, 1.5)), 2),
        int(_clamp(genome.transport_priority_from_day, 20, 30)),
    )


def to_policy(genome: PolicyGenome) -> FarmPolicy:
    genome = repair(genome)
    crops = tuple(
        _plan(crop, getattr(genome, f"{crop.lower()}_plots"))
        for crop in PREMIUM_CROPS
        if getattr(genome, f"{crop.lower()}_plots") > 0
    )
    return FarmPolicy(
        crops=crops, max_hands_per_day=genome.max_hands,
        minimum_cash_after_hire=genome.operating_cash_reserve,
        last_hiring_day=28,
        selling=SellingPlan(genome.minimum_price_ratio, genome.liquidate_day,
                            genome.shed_pressure_limit),
        land=LandPlan(genome.target_quadrants, genome.operating_cash_reserve,
                      0, 18),
        operating_cash_reserve=genome.operating_cash_reserve,
        global_task_scheduling=True, persistent_task_bonus=40.0,
        execution=ExecutionOptions(
            transport_priority_from_day=(
                None if genome.transport_priority_from_day >= 30
                else genome.transport_priority_from_day
            )
        ),
    )


def random_genome(rng: random.Random) -> PolicyGenome:
    return repair(PolicyGenome(
        rng.randint(0, 50), rng.randint(0, 40), rng.randint(0, 40),
        rng.randint(0, 10), rng.randrange(0, 5001, 100), rng.randint(1, 4),
        rng.randint(20, 29), rng.randint(20, 100), round(rng.uniform(0, 1.5), 2),
        rng.randint(20, 30),
    ))


def crossover(first: PolicyGenome, second: PolicyGenome, rng: random.Random) -> PolicyGenome:
    return repair(PolicyGenome(**{
        name: rng.choice((getattr(first, name), getattr(second, name)))
        for name in asdict(first)
    }))


def mutate(genome: PolicyGenome, rng: random.Random, rate: float = 0.2) -> PolicyGenome:
    values = asdict(genome)
    steps = {
        "melon_plots": 4, "tomato_plots": 3, "strawberry_plots": 3,
        "max_hands": 1, "operating_cash_reserve": 200, "target_quadrants": 1,
        "liquidate_day": 1, "shed_pressure_limit": 10,
        "minimum_price_ratio": 0.1, "transport_priority_from_day": 1,
    }
    for name, step in steps.items():
        if rng.random() < rate:
            values[name] += step * rng.choice((-1, 1))
    return repair(PolicyGenome(**values))


def mechanistic_proxy_fitness(genome: PolicyGenome, context: SearchContext) -> float:
    """Fast prescreener; explicit economics proxy, never a trained surrogate."""
    genome, policy = repair(genome), to_policy(genome)
    days_left = max(0, 30 - context.day)
    prices, inventory, opponent = context.prices, context.inventory, context.opponent
    crop_value = seed_cost = service_hours = 0.0
    for plan in policy.crops:
        own_supply = plan.target_plots * max(1, CROP_ECONOMICS[plan.crop].max_yield)
        future_price = forecast_price(
            plan.crop,
            current_inventory=int(inventory.get(plan.crop, MARKET_PARAMS[plan.crop][1])),
            horizon_days=days_left, unlocked_shops=context.town_shops,
            own_supply=own_supply, opponent_supply=int(opponent.get(plan.crop, 0)) * 3,
        )
        crop_value += plan.target_plots * projected_crop_profit(
            plan, current_price=future_price, remaining_days=days_left,
            opponent_plots=int(opponent.get(plan.crop, 0)),
        )
        seed_cost += plan.target_plots * plan.seed_price
        service_hours += plan.target_plots * max(1, days_left) * 1.5
    hire_cost = sum(fibonacci_hire_cost(index) for index in range(genome.max_hands))
    capacity = (genome.max_hands + 1) * 20 * max(1, days_left)
    capacity_penalty = max(0.0, service_hours - capacity) * 25.0
    idle_penalty = max(0.0, capacity - service_hours) * 0.2
    land_cost = sum(LAND_PRICES[:max(0, genome.target_quadrants - context.unlocked_quadrants)])
    cash_shortfall = max(0.0, seed_cost + hire_cost + land_cost
                         + genome.operating_cash_reserve - context.money)
    infeasible = sum(plan.target_plots * plan.seed_price for plan in policy.crops
                     if context.day + plan.harvest_age_days > SEASON_LAST_DAY)
    return float(crop_value - seed_cost - hire_cost - land_cost - capacity_penalty
                 - idle_penalty - 1.5 * cash_shortfall - 2.0 * infeasible)


def initial_population(size: int, rng: random.Random) -> list[PolicyGenome]:
    if size < 2:
        raise ValueError("population size must be at least 2")
    population = [repair(BASELINE_GENOME)]
    while len(population) < size:
        candidate = random_genome(rng)
        if candidate not in population:
            population.append(candidate)
    return population


def ranked_population(size: int, *, ea_seed: int,
                      context: SearchContext = SearchContext()) -> list[tuple[PolicyGenome, float]]:
    population = initial_population(size, random.Random(ea_seed))
    return sorted(((genome, mechanistic_proxy_fitness(genome, context))
                   for genome in population), key=lambda item: item[1], reverse=True)
