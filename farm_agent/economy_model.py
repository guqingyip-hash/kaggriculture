"""Pure crop, market, Town, labour, and land-return estimates."""

from collections import Counter
from dataclasses import dataclass
import math

from .models import CropPlan


@dataclass(frozen=True)
class CropEconomics:
    first_yield_day: int
    max_yield_day: int
    max_yield: int
    ongoing: bool
    production_interval: int = 0


CROP_ECONOMICS = {
    "WHEAT": CropEconomics(2, 4, 6, False),
    "CARROT": CropEconomics(2, 3, 4, False),
    "TOMATO": CropEconomics(8, 8, 4, True, 1),
    "STRAWBERRY": CropEconomics(10, 10, 4, True, 2),
    "MELON": CropEconomics(10, 12, 6, False),
}

MARKET_PARAMS = {
    "WHEAT": (25, 10000, 400, "sqrt", 0.80, "log", 0.20),
    "CARROT": (35, 10000, 450, "hinge", 1.00, "sqrt", 0.70),
    "TOMATO": (60, 10000, 200, "hinge", 0.40, "sqrt", 0.60),
    "STRAWBERRY": (120, 10000, 100, "sqrt", 0.70, "linear", 1.60),
    "MELON": (250, 10000, 300, "log", 0.20, "sq", 3.60),
    "EGG": (50, 10000, 332, "hinge", 0.40, "log", 0.20),
    "MILK": (160, 10000, 122, "sqrt", 0.60, "linear", 1.60),
    "WOOL": (200, 10000, 105, "log", 0.20, "sq", 3.20),
    "FERTILIZER": (100, 10000, 200, "linear", 0.40, "linear", 0.40),
}

SHOP_PRODUCTS = {
    "BAKERY": ("EGG", "WHEAT"),
    "PIZZA_SHOP": ("MILK", "TOMATO", "WHEAT"),
    "BRUNCH_SPOT": ("EGG", "WHEAT", "STRAWBERRY"),
    "YARN_STORE": ("WOOL",),
    "ICE_CREAM_SHOP": ("STRAWBERRY", "MILK", "WHEAT"),
    "PET_CAFE": ("CARROT",),
    "SMOOTHIE_SHOP": ("STRAWBERRY", "MILK"),
    "FARMERS_MARKET": ("WHEAT", "CARROT", "TOMATO", "STRAWBERRY"),
}


def _shape(name: str, value: float, threshold: float) -> float:
    value = max(0.0, value)
    if name == "linear":
        return value
    if name == "sq":
        return value * value
    if name == "sqrt":
        return math.sqrt(value)
    if name == "log":
        return math.log1p(value)
    if name == "hinge":
        unit = value / threshold if threshold > 0 else value
        return unit + 8.0 * max(0.0, unit - 1.0) ** 2
    return value


def market_price(product: str, inventory: int) -> int:
    """Mirror the official 1.32.7 public inventory-price curve."""
    base, initial, threshold, below, below_target, above, above_target = (
        MARKET_PARAMS[product]
    )
    if inventory < initial:
        amplitude = below_target * base / _shape(below, threshold, threshold)
        price = base + amplitude * _shape(below, initial - inventory, threshold)
    else:
        amplitude = above_target * base / _shape(above, threshold, threshold)
        price = base - amplitude * _shape(above, inventory - initial, threshold)
    return max(1, int(round(price)))


def town_demand_per_day(unlocked_shops: tuple[str, ...] | list[str]) -> dict[str, int]:
    """Estimate default Town demand: six shop ticks plus one center tick/day."""
    demand: Counter[str] = Counter({
        product: 1 for product in MARKET_PARAMS if product != "FERTILIZER"
    })
    for shop in unlocked_shops:
        products = SHOP_PRODUCTS.get(shop, ())
        units_per_tick = 2 if len(products) == 1 else 1
        for product in products:
            demand[product] += 6 * units_per_tick
    return dict(demand)


def expected_crop_units(
    crop: str, available_days: int, *, fertilized: bool = False
) -> int:
    """Expected lifetime units reachable within available days.

    Non-ongoing crops gain one unit on each watered day in their yield window
    (two with fertilizer). Ongoing crops produce one unit per interval.
    """
    facts = CROP_ECONOMICS[crop]
    if available_days < facts.first_yield_day:
        return 0
    if facts.ongoing:
        productions = 1 + (
            available_days - facts.first_yield_day
        ) // max(1, facts.production_interval)
        return min(facts.max_yield, productions * (2 if fertilized else 1))
    window_start = (facts.max_yield_day + 1) // 2
    watered_yield_days = max(
        0, min(available_days, facts.max_yield_day) - window_start + 1
    )
    units = 1 + watered_yield_days * (2 if fertilized else 1)
    return min(facts.max_yield, units)


def projected_crop_profit(
    plan: CropPlan,
    *,
    current_price: int,
    remaining_days: int,
    opponent_plots: int = 0,
    opponent_supply_discount: float = 0.015,
    labour_cost: float = 0.0,
) -> float:
    """Estimate one new plot's margin before portfolio interactions."""
    units = expected_crop_units(plan.crop, remaining_days)
    if units <= 0:
        return -float(plan.seed_price)
    effective_price = max(
        1.0,
        current_price
        * (1.0 - min(0.5, opponent_plots * opponent_supply_discount)),
    )
    return units * effective_price - plan.seed_price - labour_cost


def projected_land_profit(
    crops: tuple[CropPlan, ...],
    *,
    prices: dict[str, int],
    remaining_days: int,
    land_cost: int,
    usable_new_plots: int,
    opponent_crops: dict[str, int] | None = None,
    labour_cost_per_plot: float = 20.0,
) -> float:
    """Estimate one land purchase using the best currently viable crop."""
    opponent = opponent_crops or {}
    margins = [
        projected_crop_profit(
            plan,
            current_price=int(prices.get(plan.crop, 1) or 1),
            remaining_days=remaining_days,
            opponent_plots=int(opponent.get(plan.crop, 0)),
            labour_cost=labour_cost_per_plot,
        )
        for plan in crops
    ]
    best_margin = max(margins, default=0.0)
    return usable_new_plots * max(0.0, best_margin) - land_cost


def forecast_price(
    product: str,
    *,
    current_inventory: int,
    horizon_days: int,
    unlocked_shops: tuple[str, ...] | list[str],
    own_supply: int = 0,
    opponent_supply: int = 0,
) -> int:
    demand = town_demand_per_day(unlocked_shops).get(product, 0) * horizon_days
    future_inventory = (
        current_inventory + own_supply + opponent_supply - demand
    )
    return market_price(product, future_inventory)
