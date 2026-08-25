"""Tests for staged quadrant expansion."""

import unittest

from experiment_agents.land_expansion import LAND_EXPANSION_POLICY
from farm_agent.economics import market_actions


class LandExpansionTests(unittest.TestCase):
    def orders(self, *, money, unlocked, day=0):
        return market_actions(
            money=money,
            shed={},
            seeds={},
            tiles=[[None]],
            day=day,
            hour=1,
            policy=LAND_EXPANSION_POLICY,
            unlocked_quadrants=unlocked,
        )

    def test_buys_next_land_when_reserve_is_preserved(self):
        self.assertIn(["BUY_LAND"], self.orders(money=2500, unlocked=("NW",)))
        self.assertIn(
            ["BUY_LAND"],
            self.orders(money=3500, unlocked=("NW", "NE")),
        )

    def test_does_not_buy_land_below_reserve(self):
        self.assertNotIn(
            ["BUY_LAND"], self.orders(money=2499, unlocked=("NW",))
        )

    def test_seed_orders_preserve_operating_cash(self):
        orders = self.orders(money=3000, unlocked=("NW", "NE", "SW", "SE"))
        spending = sum(
            next(plan.seed_price for plan in LAND_EXPANSION_POLICY.crops
                 if plan.crop == order[1]) * order[2]
            for order in orders if order[0] == "BUY_SEED"
        )
        self.assertLessEqual(spending, 1500)

    def test_stops_after_four_quadrants_or_deadline(self):
        self.assertNotIn(
            ["BUY_LAND"],
            self.orders(money=10000, unlocked=("NW", "NE", "SW", "SE")),
        )
        self.assertNotIn(
            ["BUY_LAND"], self.orders(money=10000, unlocked=("NW",), day=16)
        )

    def test_expansion_policy_has_capacity_for_new_land(self):
        self.assertEqual(
            sum(plan.target_plots for plan in LAND_EXPANSION_POLICY.crops), 28
        )
        self.assertEqual(LAND_EXPANSION_POLICY.max_hands_per_day, 10)


if __name__ == "__main__":
    unittest.main()
