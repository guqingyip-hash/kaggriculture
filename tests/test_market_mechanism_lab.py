"""Contract tests for the controlled market-mechanism lab."""

import unittest

from scripts.market_mechanism_lab import (
    PREMIUM_PRODUCTS,
    regime_summary,
    release_orders,
    shock_regimes,
    supply_policy_for,
)


class MarketMechanismLabTests(unittest.TestCase):
    def test_regimes_include_one_control_and_requested_release_days(self):
        self.assertEqual(
            shock_regimes((12, 24)),
            {"control_hold": None, "release_day_12": 12, "release_day_24": 24},
        )

    def test_release_orders_only_sell_available_premium_products(self):
        orders = release_orders({
            "private": {"shed": {"MELON": 3, "TOMATO": 0, "STRAWBERRY": 2, "WHEAT": 9}}
        })
        self.assertEqual(orders, [["SELL", "MELON", 3], ["SELL", "STRAWBERRY", 2]])
        self.assertEqual({order[1] for order in orders}, {"MELON", "STRAWBERRY"})
        self.assertTrue(all(order[1] in PREMIUM_PRODUCTS for order in orders))

    def test_release_cap_limits_each_product_without_changing_product_set(self):
        orders = release_orders(
            {"private": {"shed": {"MELON": 10, "TOMATO": 2}}},
            max_units_per_product=3,
        )
        self.assertEqual(orders, [["SELL", "MELON", 3], ["SELL", "TOMATO", 2]])

    def test_summary_reports_outcomes_and_score_mean(self):
        summary = regime_summary([
            {"score": 100.0, "score_difference": 30.0, "outcome": "win"},
            {"score": 200.0, "score_difference": -10.0, "outcome": "loss"},
        ])
        self.assertEqual(summary["games"], 2)
        self.assertEqual(summary["mean_focal_score"], 150.0)
        self.assertEqual(summary["wins"], 1)
        self.assertEqual(summary["losses"], 1)

    def test_single_product_supplier_is_specialized_and_holds_output(self):
        policy = supply_policy_for(("TOMATO",))
        self.assertEqual(policy.crops[0].crop, "TOMATO")
        self.assertEqual(policy.crops[0].target_plots, 24)
        self.assertEqual(policy.selling.minimum_price_ratio, 9.0)


if __name__ == "__main__":
    unittest.main()
