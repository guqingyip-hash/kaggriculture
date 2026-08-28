"""Tests for the multi-species livestock annuity challenger."""

import math
import unittest

from farm_agent.economics import (
    BASE_PRODUCT_PRICES,
    MAX_MARKET_ORDERS,
    market_actions,
)
from farm_agent.economy_model import MARKET_PARAMS, market_price
from farm_agent.models import (
    AnimalPlan,
    FarmPolicy,
    SellingPlan,
    animal_plans,
)
from farm_agent.planning import plan_unit_action
from farm_agent.state import AgentState
from farm_agent.strategy import (
    generate_candidate_plans,
    livestock_annuity_policy,
    select_candidate_plan,
    v16_bootstrap_livestock_policy,
)


def state(*, shops=(), day=3):
    tiles = [[None for _ in range(5)] for _ in range(5)]
    farms = [
        {
            "money": 30000,
            "farmer": [4, 4],
            "hands": [],
            "tiles": tiles,
            "hires_today": 0,
            "unlocked_quadrants": ["NW"],
        },
        {
            "money": 3000,
            "farmer": [4, 4],
            "hands": [],
            "tiles": tiles,
            "hires_today": 0,
            "unlocked_quadrants": ["NW"],
        },
    ]
    return AgentState.from_observation({
        "player": 0,
        "day": day,
        "hour": 0,
        "farms": farms,
        "private": {"shed": {}, "seeds": {}, "inventories": [{}]},
        "market": {
            "prices": {p: MARKET_PARAMS[p][0] for p in MARKET_PARAMS},
            "inventory": {p: MARKET_PARAMS[p][1] for p in MARKET_PARAMS},
        },
        "town": {"unlocked_shops": list(shops)},
    })


HERD = (
    AnimalPlan("COW", "PASTURE", 2, 11, care=True, collect_fertilizer=True,
               buy_feed=True),
    AnimalPlan("SHEEP", "PASTURE", 2, 11, care=True, collect_fertilizer=True,
               buy_feed=True),
)


class AnimalPlansHelperTests(unittest.TestCase):
    def test_default_policy_falls_back_to_single_animal(self):
        self.assertEqual(animal_plans(FarmPolicy(crops=())), (AnimalPlan(),))

    def test_multi_species_policy_returns_herd(self):
        policy = FarmPolicy(crops=(), animals=HERD)
        self.assertEqual(animal_plans(policy), HERD)


class MarketActionsHerdTests(unittest.TestCase):
    def test_multi_species_buys_both_animals_and_feed(self):
        orders = market_actions(
            money=100000, shed={}, seeds={}, tiles=[[None]], day=0,
            policy=FarmPolicy(crops=(), animals=HERD),
        )
        self.assertIn(["BUY_ANIMAL", "COW", 2], orders)
        self.assertIn(["BUY_ANIMAL", "SHEEP", 2], orders)
        self.assertIn(
            ["BUY_PRODUCT", "WHEAT", 3 * 4],
            orders,
        )

    def test_hires_never_starve_buys_and_sells(self):
        # Regression: hires ran first and filled all 10 order slots, so no
        # animal/seed/feed buy and no sell ever reached the engine (the
        # 500-points-every-game collapse).
        policy = livestock_annuity_policy(())
        orders = market_actions(
            money=100000, shed={"FERTILIZER": 10}, seeds={}, tiles=[[None]],
            day=0, policy=policy, prices={"FERTILIZER": 100},
        )
        self.assertLess(len(orders), 10 + 1)
        self.assertTrue(any(order[0] == "BUY_ANIMAL" for order in orders))
        self.assertTrue(any(order[0] == "BUY_SEED" for order in orders))
        self.assertTrue(any(order[0] == "SELL" for order in orders))
        self.assertTrue(any(order[0] == "HIRE" for order in orders))
        self.assertLess(
            sum(order[0] == "HIRE" for order in orders), MAX_MARKET_ORDERS
        )

    def test_feed_purchase_respects_affordability(self):
        orders = market_actions(
            money=0, shed={}, seeds={}, tiles=[[None]], day=0,
            policy=FarmPolicy(crops=(), animals=HERD),
        )
        self.assertFalse(any(order[0] == "BUY_PRODUCT" for order in orders))

    def test_single_species_without_buy_feed_buys_no_wheat(self):
        policy = FarmPolicy(
            crops=(), animal=AnimalPlan(target_count=1, last_purchase_day=18),
        )
        orders = market_actions(
            money=100000, shed={}, seeds={}, tiles=[[None]], day=0,
            policy=policy,
        )
        self.assertIn(["BUY_ANIMAL", "GOOSE", 1], orders)
        self.assertFalse(any(order[0] == "BUY_PRODUCT" for order in orders))

    def test_wheat_sell_reserve_covers_three_days_of_feed(self):
        policy = FarmPolicy(
            crops=(), animals=HERD,
            selling=SellingPlan(liquidate_from_day=27),
        )
        orders = market_actions(
            money=0, shed={"WHEAT": 20}, seeds={}, tiles=[[None]], day=12,
            policy=policy,
        )
        self.assertIn(["SELL", "WHEAT", 20 - 3 * 4], orders)

    def test_liquidation_day_sells_the_whole_wheat_reserve(self):
        policy = FarmPolicy(
            crops=(), animals=HERD,
            selling=SellingPlan(liquidate_from_day=27),
        )
        orders = market_actions(
            money=0, shed={"WHEAT": 10}, seeds={}, tiles=[[None]], day=27,
            policy=policy,
        )
        self.assertIn(["SELL", "WHEAT", 10], orders)

    def test_feed_purchase_stops_from_day_28(self):
        policy = FarmPolicy(crops=(), animals=HERD)
        for day in (28, 29):
            orders = market_actions(
                money=100000, shed={}, seeds={}, tiles=[[None]], day=day,
                policy=policy,
            )
            self.assertFalse(
                any(order[:2] == ["BUY_PRODUCT", "WHEAT"] for order in orders)
            )

    def test_feed_purchase_still_runs_before_day_28(self):
        orders = market_actions(
            money=100000, shed={}, seeds={}, tiles=[[None]], day=27,
            policy=FarmPolicy(crops=(), animals=HERD),
        )
        self.assertIn(["BUY_PRODUCT", "WHEAT", 3 * 4], orders)


class ImpactSortedSellingTests(unittest.TestCase):
    products = ("WHEAT", "WOOL")

    def _orders(self, *, impact_sorted):
        shed = {product: 10 for product in self.products}
        inventory = {p: MARKET_PARAMS[p][1] for p in MARKET_PARAMS}
        policy = FarmPolicy(
            crops=(), selling=SellingPlan(impact_sorted=impact_sorted),
        )
        orders = market_actions(
            money=0, shed=shed, seeds={}, tiles=[[None]], day=27,
            policy=policy, market_inventory=inventory,
        )
        return [order for order in orders if order[0] == "SELL"]

    def _impact(self, product, quantity):
        inventory = MARKET_PARAMS[product][1]
        return quantity * (
            market_price(product, inventory)
            - market_price(product, inventory + quantity)
        )

    def test_impact_sorted_prioritizes_largest_price_drop(self):
        self.assertNotEqual(
            self._impact("WHEAT", 10), self._impact("WOOL", 10),
        )
        orders = self._orders(impact_sorted=True)
        ranked = sorted(
            self.products,
            key=lambda product: self._impact(product, 10),
            reverse=True,
        )
        self.assertEqual([order[1] for order in orders], list(ranked))

    def test_unsorted_preserves_base_price_iteration_order(self):
        orders = self._orders(impact_sorted=False)
        expected = [
            product for product in BASE_PRODUCT_PRICES
            if product in self.products
        ]
        self.assertEqual([order[1] for order in orders], expected)


class MultiSpeciesPlanningTests(unittest.TestCase):
    def _policy(self):
        return FarmPolicy(crops=(), animals=HERD)

    def test_carried_cow_places_into_empty_pasture(self):
        plan = plan_unit_action(
            tiles=[[{"kind": "PASTURE"}]],
            position=(0, 0),
            inventory={"COW": 1},
            seeds={},
            day=0,
            policy=self._policy(),
        )
        self.assertEqual(plan.action, ["PLACE", "COW"])

    def test_carried_wheat_feeds_hungry_sheep(self):
        sheep = {
            "kind": "PASTURE", "animal": "SHEEP", "fed_today": False,
            "cared_today": False, "yield_units": 0,
            "fertilizer_available": False,
        }
        plan = plan_unit_action(
            tiles=[[sheep]],
            position=(0, 0),
            inventory={"WHEAT": 1},
            seeds={},
            day=0,
            policy=self._policy(),
        )
        self.assertEqual(plan.action, ["FEED"])

    def test_shed_pickup_carries_enough_wheat_for_whole_tour(self):
        tiles = [[None for _ in range(5)] for _ in range(5)]
        for x, y in ((0, 0), (4, 0)):
            tiles[y][x] = {
                "kind": "PASTURE", "animal": "COW", "fed_today": False,
                "cared_today": False, "yield_units": 0,
                "fertilizer_available": False,
            }
        plan = plan_unit_action(
            tiles=tiles,
            position=(1, 1),
            inventory={},
            seeds={},
            shed={"WHEAT": 5},
            day=0,
            policy=self._policy(),
        )
        self.assertEqual(plan.action, ["PICKUP", "WHEAT", min(2, 5)])

    def test_structure_deficit_counts_both_species(self):
        cow = {
            "kind": "PASTURE", "animal": "COW", "fed_today": True,
            "cared_today": True, "yield_units": 0,
            "fertilizer_available": False,
        }
        sheep = {
            "kind": "PASTURE", "animal": "SHEEP", "fed_today": True,
            "cared_today": True, "yield_units": 0,
            "fertilizer_available": False,
        }
        plan = plan_unit_action(
            tiles=[[cow, sheep], [None, None]],
            position=(1, 1),
            inventory={},
            seeds={},
            day=0,
            policy=self._policy(),
        )
        self.assertEqual(plan.action, ["BUILD_PASTURE"])


class OnTileAnimalServiceTests(unittest.TestCase):
    """Units must service the animal underfoot before leaving for the shed."""

    def _policy(self):
        return FarmPolicy(crops=(), animals=HERD)

    def _tiles(self, cow_tile, cow_position=(0, 0)):
        tiles = [[None for _ in range(5)] for _ in range(5)]
        tiles[cow_position[1]][cow_position[0]] = cow_tile
        tiles[4][4] = {
            "kind": "PASTURE", "animal": "SHEEP", "fed_today": False,
            "cared_today": False, "yield_units": 0,
            "fertilizer_available": False,
        }
        return tiles

    def _plan(self, cow_tile, position=(0, 0)):
        return plan_unit_action(
            tiles=self._tiles(cow_tile, cow_position=position),
            position=position,
            inventory={},
            seeds={},
            shed={"WHEAT": 5},
            day=0,
            policy=self._policy(),
        )

    def test_care_beats_shed_pickup_for_fed_uncared_cow(self):
        cow = {
            "kind": "PASTURE", "animal": "COW", "fed_today": True,
            "cared_today": False, "yield_units": 0,
            "fertilizer_available": False,
        }
        self.assertEqual(self._plan(cow).action, ["CARE"])

    def test_harvest_beats_shed_pickup_when_yield_is_ready(self):
        cow = {
            "kind": "PASTURE", "animal": "COW", "fed_today": True,
            "cared_today": False, "yield_units": 2,
            "fertilizer_available": False,
        }
        self.assertEqual(self._plan(cow).action, ["HARVEST"])

    def test_fully_serviced_tile_falls_through_to_feed_run(self):
        cow = {
            "kind": "PASTURE", "animal": "COW", "fed_today": True,
            "cared_today": True, "yield_units": 0,
            "fertilizer_available": False,
        }
        plan = self._plan(cow, position=(1, 1))
        self.assertEqual(plan.action, ["PICKUP", "WHEAT", 1])


class LivestockAnnuityCandidateTests(unittest.TestCase):
    def _herd(self, plans):
        candidate = next(
            plan for plan in plans if plan.name == "livestock_annuity"
        )
        return {
            plan.animal: plan.target_count for plan in candidate.policy.animals
        }

    def _plans(self, *args, **kwargs):
        return generate_candidate_plans(
            *args, allow_livestock_annuity=True, **kwargs
        )

    def test_generator_registers_livestock_annuity_family(self):
        plans = self._plans(state())
        names = {plan.name for plan in plans}
        self.assertIn("livestock_annuity", names)
        self.assertTrue(all(math.isfinite(plan.total_score) for plan in plans))
        self.assertIn(select_candidate_plan(plans), plans)

    def test_livestock_annuity_is_opt_in_not_default(self):
        plans = generate_candidate_plans(state())
        self.assertNotIn("livestock_annuity", {plan.name for plan in plans})

    def test_default_herd_is_eight_cow_six_sheep(self):
        self.assertEqual(self._herd(self._plans(state())),
                         {"COW": 8, "SHEEP": 6})

    def test_yarn_store_pushes_sheep_heavy_herd(self):
        herd = self._herd(self._plans(state(shops=("YARN_STORE",))))
        self.assertGreater(herd["SHEEP"], herd["COW"])

    def test_milk_shop_pushes_cow_heavy_herd(self):
        herd = self._herd(
            self._plans(state(shops=("PIZZA_SHOP",)))
        )
        self.assertGreater(herd["COW"], herd["SHEEP"])

    def test_policy_factory_matches_champion_blueprint(self):
        policy = livestock_annuity_policy(())
        self.assertTrue(all(plan.buy_feed for plan in policy.animals))
        self.assertTrue(all(plan.care for plan in policy.animals))
        self.assertTrue(all(plan.collect_fertilizer for plan in policy.animals))
        self.assertTrue(all(plan.last_purchase_day == 11
                            for plan in policy.animals))
        self.assertTrue(policy.selling.impact_sorted)
        self.assertEqual(policy.animal.target_count, 0)
        self.assertFalse(policy.workload_based_hiring)
        self.assertEqual(policy.max_hands_per_day, 12)
        self.assertEqual(policy.land.target_quadrants, 3)
        self.assertEqual(policy.land.minimum_cash_after_purchase, 500)
        self.assertEqual(policy.land.earliest_purchase_day, 2)
        self.assertEqual(policy.land.last_purchase_day, 18)


class V16BootstrapPolicyTests(unittest.TestCase):
    def _cows(self, day):
        return next(
            plan.target_count
            for plan in v16_bootstrap_livestock_policy(day).animals
            if plan.animal == "COW"
        )

    def test_bootstrap_stages_cows_after_day_four(self):
        self.assertEqual(self._cows(0), 1)
        self.assertEqual(self._cows(4), 1)
        self.assertEqual(self._cows(5), 2)
        self.assertEqual(self._cows(8), 5)
        self.assertEqual(self._cows(20), 5)

    def test_component_knobs_isolate_each_mechanism(self):
        no_ramp = v16_bootstrap_livestock_policy(8, staged_cows=False)
        self.assertEqual(
            next(plan.target_count for plan in no_ramp.animals
                 if plan.animal == "COW"), 1,
        )
        one_quadrant = v16_bootstrap_livestock_policy(
            8, target_quadrants=1,
        )
        self.assertEqual(one_quadrant.land.target_quadrants, 1)
        wheat_only = v16_bootstrap_livestock_policy(
            8, diversified_crops=False,
        )
        self.assertEqual([plan.crop for plan in wheat_only.crops], ["WHEAT"])

    def test_bootstrap_is_opt_in_candidate(self):
        plans = generate_candidate_plans(state(), allow_v16_bootstrap=True)
        candidate = next(
            plan for plan in plans if plan.name == "v16_bootstrap_livestock"
        )
        self.assertEqual(
            {plan.animal: plan.target_count for plan in candidate.policy.animals},
            {"COW": 1, "SHEEP": 1},
        )
        self.assertFalse(candidate.policy.workload_based_hiring)

    def test_strawberry_milk_variants_change_only_the_named_income_arm(self):
        strawberry_milk = next(
            plan for plan in generate_candidate_plans(
                state(), allow_v16_bootstrap=True,
                v16_bootstrap_variant="strawberry_milk",
            ) if plan.name == "v16_bootstrap_livestock"
        ).policy
        strawberry_no_cow = next(
            plan for plan in generate_candidate_plans(
                state(), allow_v16_bootstrap=True,
                v16_bootstrap_variant="strawberry_no_cow",
            ) if plan.name == "v16_bootstrap_livestock"
        ).policy
        cow_no_strawberry = next(
            plan for plan in generate_candidate_plans(
                state(), allow_v16_bootstrap=True,
                v16_bootstrap_variant="cow_no_strawberry",
            ) if plan.name == "v16_bootstrap_livestock"
        ).policy
        self.assertEqual(
            [plan.crop for plan in strawberry_milk.crops],
            ["WHEAT", "STRAWBERRY"],
        )
        self.assertEqual(
            next(plan.target_count for plan in strawberry_no_cow.animals
                 if plan.animal == "COW"), 0,
        )
        self.assertNotIn(
            "STRAWBERRY", [plan.crop for plan in cow_no_strawberry.crops],
        )


if __name__ == "__main__":
    unittest.main()
