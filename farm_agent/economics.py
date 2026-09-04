"""Hiring, selling, and purchasing decisions.

This module owns monetary budgets. Unit-task planning must not spend money or
emit market orders.
"""

import math

from .board import animal_positions, crop_positions, weed_positions
from .models import Action, FarmPolicy, Tile, animal_plans
from .economy_model import market_price, projected_crop_profit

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
    if product == "WHEAT":
        feed_herd = sum(
            plan.target_count
            for plan in animal_plans(policy)
            if plan.buy_feed and plan.target_count > 0
        )
        if feed_herd > 0:
            # Match the feed-buy block in market_actions: keep roughly three
            # days of WHEAT instead of churning the reserve through the
            # near-zero sell/buy round trip.
            return sum(
                max(1, int(plan.feed_reserve_days)) * plan.target_count
                for plan in animal_plans(policy)
                if plan.buy_feed and plan.target_count > 0
            )
        herd = sum(plan.target_count for plan in animal_plans(policy))
        if herd > 0:
            return herd
    if product == "FERTILIZER" and policy.fertilizer.enabled:
        return policy.fertilizer.max_stock
    return 0


def _selling_orders(
    *, shed: dict[str, int], prices: dict[str, int], day: int,
    policy: FarmPolicy, market_inventory: dict[str, int] | None = None,
) -> list[Action]:
    orders: list[Action] = []
    shed_total = sum(max(0, int(value)) for value in shed.values())
    for product, base_price in BASE_PRODUCT_PRICES.items():
        stored = int(shed.get(product, 0))
        price = int(prices.get(product, base_price))
        liquidating = day >= policy.selling.liquidate_from_day
        should_sell = (
            liquidating
            or shed_total >= policy.selling.shed_pressure_limit
            or price >= base_price * policy.selling.minimum_ratio_for(product)
        )
        # Liquidation keeps no reserve: stored feed wheat is worthless at
        # final scoring, which pays final cash only.
        reserve = 0 if liquidating else _reserve_for_operations(product, policy)
        quantity = max(0, stored - reserve)
        if quantity > 0 and should_sell:
            orders.append(["SELL", product, quantity])
    if policy.selling.impact_sorted and market_inventory is not None:
        def price_impact(order: Action) -> float:
            product, quantity = str(order[1]), int(order[2])
            inventory = int(market_inventory.get(product, 10000))
            return quantity * (
                market_price(product, inventory)
                - market_price(product, inventory + quantity)
            )
        orders.sort(key=price_impact, reverse=True)
    return orders


def market_actions(
    *, money: float, shed: dict[str, int], seeds: dict[str, int],
    tiles: list[list[Tile]], day: int, policy: FarmPolicy, hour: int = 0,
    hires_today: int = 0, prices: dict[str, int] | None = None,
    market_inventory: dict[str, int] | None = None,
    carried_inventories: list[dict[str, int]] | None = None,
    unlocked_quadrants: tuple[str, ...] | list[str] = ("NW",),
    opponent_crops: dict[str, int] | None = None,
    animal_purchases_today: dict[str, int] | None = None,
    current_hand_count: int = 0,
) -> list[Action]:
    """Build an ordered market queue under one shared cash budget."""
    orders: list[Action] = []
    remaining_money = int(money)
    planned_hires = int(hires_today)
    operating_reserve = max(0, int(policy.operating_cash_reserve))
    useful_hand_limit = estimated_required_hands(
        tiles=tiles, seeds=seeds, money=money, policy=policy
    )
    if policy.target_hands is not None:
        useful_hand_limit = min(
            useful_hand_limit,
            max(0, int(policy.target_hands) - max(0, int(current_hand_count))),
        )

    def affordable_quantity(cost: int, requested: int) -> int:
        spendable = max(0, remaining_money - operating_reserve)
        return min(requested, spendable // max(1, cost))

    # Hires are planned first (they hold cash priority, matching the legacy
    # contract) but appended only after all other orders: a hire loop that
    # fills the 10-order queue starves every buy and sell (observed: 10
    # HIREs/day, zero buys, zero income). Whatever slots remain go to hires.
    hire_orders: list[Action] = []
    while should_hire(
        money=remaining_money, hires_today=planned_hires,
        day=day, hour=hour, policy=policy, maximum_hands=useful_hand_limit,
    ):
        hire_orders.append(["HIRE"])
        remaining_money -= fibonacci_hire_cost(planned_hires)
        planned_hires += 1

    current_prices = prices or {}
    for order in _selling_orders(
        shed=shed, prices=current_prices, day=day, policy=policy,
        market_inventory=market_inventory,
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
        and LAND_PRICES[extra_index] <= policy.land.maximum_purchase_budget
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

    purchases_today = animal_purchases_today or {}
    for plan in animal_plans(policy):
        if (
            plan.target_count <= 0
            or day < plan.earliest_purchase_day
            or day > plan.last_purchase_day
        ):
            continue
        animal = plan.animal
        placed = len(animal_positions(tiles, animal))
        carried = sum(
            int(inv.get(animal, 0)) for inv in (carried_inventories or [])
        )
        animal_deficit = max(
            0, plan.target_count - placed - int(shed.get(animal, 0)) - carried,
        )
        if animal_deficit <= 0:
            continue
        cost = ANIMAL_COSTS[animal]
        # Animal capital must preserve its own safety floor; this is separate
        # from the farm-wide operating reserve used for seeds and labour.
        spendable_after_animal_floor = max(
            0, remaining_money - max(
                operating_reserve, int(plan.minimum_cash_after_purchase)
            )
        )
        daily_remaining = max(
            0, int(plan.max_daily_purchase)
            - int(purchases_today.get(animal, 0))
        )
        quantity = min(
            animal_deficit,
            daily_remaining,
            spendable_after_animal_floor // max(1, cost),
        )
        if quantity > 0 and len(orders) < MAX_MARKET_ORDERS:
            orders.append(["BUY_ANIMAL", animal, quantity])
            remaining_money -= quantity * cost

    # Livestock feed chain: keep roughly three days of WHEAT on hand. From
    # day 28 the remaining production cannot repay bought feed, so stop.
    feed_requirement = sum(
        max(1, int(plan.feed_reserve_days)) * plan.target_count
        for plan in animal_plans(policy)
        if plan.buy_feed and plan.target_count > 0
    )
    if feed_requirement > 0 and day < 28:
        carried_wheat = sum(
            int(inv.get("WHEAT", 0)) for inv in (carried_inventories or [])
        )
        feed_deficit = max(
            0, feed_requirement - int(shed.get("WHEAT", 0)) - carried_wheat,
        )
        wheat_price = int(
            current_prices.get("WHEAT", BASE_PRODUCT_PRICES["WHEAT"])
        )
        quantity = affordable_quantity(wheat_price, feed_deficit)
        if quantity > 0 and len(orders) < MAX_MARKET_ORDERS:
            orders.append(["BUY_PRODUCT", "WHEAT", quantity])
            remaining_money -= quantity * wheat_price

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

    hire_slots = max(0, MAX_MARKET_ORDERS - len(orders))
    return hire_orders[:hire_slots] + orders
