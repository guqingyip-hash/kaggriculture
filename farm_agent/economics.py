"""Hiring, selling, and purchasing decisions.

This module owns monetary budgets. Unit-task planning must not spend money or
emit market orders.
"""

import math

from .board import animal_positions, crop_positions, weed_positions
from .models import Action, FarmPolicy, Tile
from .economy_model import projected_crop_profit

BASE_PRODUCT_PRICES = {
    "WHEAT": 25,
    "CARROT": 35,
    "TOMATO": 60,
    "STRAWBERRY": 120,
    "MELON": 250,
    "EGG": 50,
    "MILK": 160,
    "WOOL": 200,
    "FERTILIZER": 100,
}
ANIMAL_COSTS = {"GOOSE": 300, "COW": 400, "SHEEP": 500}
LAND_PRICES = (1000, 2000, 4000)
MAX_MARKET_ORDERS = 10


def fibonacci_hire_cost(hires_today: int, multiplier: int = 1) -> int:
    a, b = 1, 1
    for _ in range(max(0, int(hires_today))):
        a, b = b, a + b
    return int(multiplier) * a


def should_hire(
    *, money: float, hires_today: int, day: int, hour: int, policy: FarmPolicy,
    maximum_hands: int | None = None,
) -> bool:
    limit = policy.max_hands_per_day if maximum_hands is None else maximum_hands
    if limit <= 0 or hires_today >= limit:
        return False
    if day > policy.last_hiring_day or hour != 0:
        return False
    return money - fibonacci_hire_cost(hires_today) >= policy.minimum_cash_after_hire


def estimated_required_hands(
    *, tiles: list[list[Tile]], seeds: dict[str, int], money: float,
    policy: FarmPolicy,
) -> int:
    """Estimate useful daily labour instead of always hiring the hard cap.

    The estimate intentionally includes travel slack. It is a capacity gate,
    not a precise simulator: later task scheduling still decides actual work.
    """
    if not policy.workload_based_hiring:
        return policy.max_hands_per_day

    active_plants = sum(
        1 for row in tiles for tile in row
        if isinstance(tile, dict) and tile.get("kind") == "PLANT"
    )
    active_animals = sum(
        1 for row in tiles for tile in row
        if isinstance(tile, dict) and "animal" in tile
    )

    spendable = max(0, int(money) - int(policy.operating_cash_reserve))
    expected_new_plants = 0
    for plan in policy.crops:
        active = len(crop_positions(tiles, plan.crop))
        deficit = max(0, plan.target_plots - active)
        available = min(deficit, int(seeds.get(plan.crop, 0)))
        expected_new_plants += available
        deficit -= available
        affordable = min(deficit, spendable // max(1, plan.seed_price))
        expected_new_plants += affordable
        spendable -= affordable * plan.seed_price

    # Existing crops need daily routing/watering; new plots additionally need
    # routing, planting, and same-day watering. Animals require feed/care and
    # product handling. Weeds are low-priority but useful capacity fillers.
    estimated_hours = (
        active_plants * 2.5
        + expected_new_plants * 4.0
        + active_animals * 4.0
        + len(weed_positions(tiles)) * 1.5
    )
    hours_per_unit = max(1, int(policy.productive_hours_per_unit))
    required_units = max(1, math.ceil(estimated_hours / hours_per_unit))
    return min(policy.max_hands_per_day, max(0, required_units - 1))


def _reserve_for_operations(product: str, policy: FarmPolicy) -> int:
    if product == "WHEAT" and policy.animal.target_count > 0:
        return policy.animal.target_count
    if product == "FERTILIZER" and policy.fertilizer.enabled:
        return policy.fertilizer.max_stock
    return 0


def _selling_orders(
    *, shed: dict[str, int], prices: dict[str, int], day: int,
    policy: FarmPolicy
) -> list[Action]:
    orders: list[Action] = []
    shed_total = sum(max(0, int(value)) for value in shed.values())
    for product, base_price in BASE_PRODUCT_PRICES.items():
        stored = int(shed.get(product, 0))
        price = int(prices.get(product, base_price))
        should_sell = (
            day >= policy.selling.liquidate_from_day
            or shed_total >= policy.selling.shed_pressure_limit
            or price >= base_price * policy.selling.minimum_price_ratio
        )
        quantity = max(0, stored - _reserve_for_operations(product, policy))
        if quantity > 0 and should_sell:
            orders.append(["SELL", product, quantity])
    return orders


def market_actions(
    *, money: float, shed: dict[str, int], seeds: dict[str, int],
    tiles: list[list[Tile]], day: int, policy: FarmPolicy, hour: int = 0,
    hires_today: int = 0, prices: dict[str, int] | None = None,
    market_inventory: dict[str, int] | None = None,
    carried_inventories: list[dict[str, int]] | None = None,
    unlocked_quadrants: tuple[str, ...] | list[str] = ("NW",),
    opponent_crops: dict[str, int] | None = None,
) -> list[Action]:
    """Build an ordered market queue under one shared cash budget."""
    del market_inventory  # Reserved for later supply-aware EA features.
    orders: list[Action] = []
    remaining_money = int(money)
    planned_hires = int(hires_today)
    operating_reserve = max(0, int(policy.operating_cash_reserve))
    useful_hand_limit = estimated_required_hands(
        tiles=tiles, seeds=seeds, money=money, policy=policy
    )

    def affordable_quantity(cost: int, requested: int) -> int:
        spendable = max(0, remaining_money - operating_reserve)
        return min(requested, spendable // max(1, cost))

    while len(orders) < MAX_MARKET_ORDERS and should_hire(
        money=remaining_money, hires_today=planned_hires,
        day=day, hour=hour, policy=policy, maximum_hands=useful_hand_limit,
    ):
        orders.append(["HIRE"])
        remaining_money -= fibonacci_hire_cost(planned_hires)
        planned_hires += 1

    current_prices = prices or {}
    for order in _selling_orders(
        shed=shed, prices=current_prices, day=day, policy=policy
    ):
        if len(orders) >= MAX_MARKET_ORDERS:
            break
        orders.append(order)

    # The environment unlocks NE, SW, then SE. Buy at most one quadrant per
    # turn so later decisions can react to the cash and newly available area.
    unlocked_count = max(1, len(unlocked_quadrants))
    extra_index = unlocked_count - 1
    unlocked_capacity = sum(
        1 for row in tiles for tile in row if tile != "LOCKED"
    )
    productive_tiles = sum(
        1 for row in tiles for tile in row
        if isinstance(tile, dict) and tile.get("kind") != "WEED"
    )
    productive_occupancy = (
        productive_tiles / unlocked_capacity if unlocked_capacity else 0.0
    )
    if (
        unlocked_count < max(1, min(4, policy.land.target_quadrants))
        and extra_index < len(LAND_PRICES)
        and day >= policy.land.earliest_purchase_day
        and day <= policy.land.last_purchase_day
        and productive_occupancy >= policy.land.minimum_productive_occupancy
    ):
        land_cost = LAND_PRICES[extra_index]
        required_reserve = max(
            operating_reserve, policy.land.minimum_cash_after_purchase
        )
        if (
            len(orders) < MAX_MARKET_ORDERS
            and
            remaining_money - land_cost
            >= required_reserve + policy.land.seed_budget_after_purchase
        ):
            orders.append(["BUY_LAND"])
            remaining_money -= land_cost

    animal = policy.animal.animal
    placed = len(animal_positions(tiles, animal))
    carried = sum(int(inv.get(animal, 0)) for inv in (carried_inventories or []))
    animal_deficit = max(
        0, policy.animal.target_count - placed
        - int(shed.get(animal, 0)) - carried,
    )
    if day <= policy.animal.last_purchase_day and animal_deficit > 0:
        cost = ANIMAL_COSTS[animal]
        quantity = affordable_quantity(cost, animal_deficit)
        if quantity > 0 and len(orders) < MAX_MARKET_ORDERS:
            orders.append(["BUY_ANIMAL", animal, quantity])
            remaining_money -= quantity * cost

    if policy.fertilizer.enabled:
        carried_fertilizer = sum(
            int(inv.get("FERTILIZER", 0)) for inv in (carried_inventories or [])
        )
        deficit = max(
            0, policy.fertilizer.max_stock
            - int(shed.get("FERTILIZER", 0)) - carried_fertilizer,
        )
        price = int(current_prices.get("FERTILIZER", 100))
        if deficit > 0 and price <= policy.fertilizer.maximum_buy_price:
            quantity = affordable_quantity(price, deficit)
            if quantity > 0 and len(orders) < MAX_MARKET_ORDERS:
                orders.append(["BUY_PRODUCT", "FERTILIZER", quantity])
                remaining_money -= quantity * price

    crop_plans = list(policy.crops)
    if policy.dynamic_crop_ranking:
        crop_plans.sort(
            key=lambda plan: projected_crop_profit(
                plan,
                current_price=int(current_prices.get(
                    plan.crop, BASE_PRODUCT_PRICES.get(plan.crop, 1)
                )),
                remaining_days=max(0, 30 - day),
                opponent_plots=int((opponent_crops or {}).get(plan.crop, 0)),
            ),
            reverse=True,
        )
    for crop_plan in crop_plans:
        if day > crop_plan.last_planting_day:
            continue
        deficit = max(
            0, crop_plan.target_plots
            - len(crop_positions(tiles, crop_plan.crop))
            - int(seeds.get(crop_plan.crop, 0)),
        )
        quantity = affordable_quantity(crop_plan.seed_price, deficit)
        if quantity > 0 and len(orders) < MAX_MARKET_ORDERS:
            orders.append(["BUY_SEED", crop_plan.crop, quantity])
            remaining_money -= quantity * crop_plan.seed_price
    return orders
