"""Unit tests for heterogeneous market observability experiments."""

import unittest

from scripts.analyze_market_observability import metrics, value
from scripts.collect_market_observability import (
    ProducerScenario,
    labelled_rows,
    opponent_crop_features,
    producer_policy,
)


class MarketObservabilityTests(unittest.TestCase):
    def test_opponent_crop_features_include_quantity_and_stage(self):
        obs = {
            "player": 0,
            "day": 7,
            "farms": [
                {"tiles": []},
                {"tiles": [[
                    {"kind": "PLANT", "crop": "TOMATO", "planted_day": 1},
                    {"kind": "PLANT", "crop": "TOMATO", "planted_day": 6},
                ]]},
            ],
        }
        features = opponent_crop_features(obs)
        self.assertEqual(features["opponent_count_TOMATO"], 2.0)
        self.assertEqual(features["opponent_mean_age_TOMATO"], 3.5)
        self.assertEqual(features["opponent_near_mature_TOMATO"], 0.0)

    def test_delayed_scenario_changes_policy_composition(self):
        scenario = ProducerScenario("test", 5, (("TOMATO", 12),))
        policy = producer_policy(scenario)
        self.assertEqual(policy.crops[0].crop, "TOMATO")
        self.assertEqual(policy.crops[0].target_plots, 12)

    def test_labelled_rows_attach_future_price_change(self):
        base = {
            "day": 0, "hour": 0,
            "market_inventory": {"WHEAT": 100},
            "town_shop_counts": {}, "opponent_money": 0,
            "opponent_hands": 0, "opponent_quadrants": 1,
            "opponent_total_plants": 0, "opponent_mean_age_all": 0,
        }
        snapshots = []
        for step, price in ((0, 10), (12, 13), (24, 15), (36, 16), (48, 17)):
            snapshots.append({**base, "step": step,
                              "market_prices": {"WHEAT": price}})
        rows = labelled_rows(
            snapshots,
            scenario=ProducerScenario("test", 0, (("WHEAT", 1),)),
            seed=1, seat=0, sample_every=12,
        )
        self.assertEqual(rows[0]["price_delta_12"], 3)
        self.assertEqual(rows[0]["price_delta_24"], 5)

    def test_metrics_reward_exact_prediction(self):
        import numpy as np
        result = metrics(np.array([1.0, -2.0]), np.array([1.0, -2.0]))
        self.assertEqual(result["mae"], 0.0)
        self.assertEqual(result["direction_accuracy"], 1.0)

    def test_price_trend_is_not_mistaken_for_product_price(self):
        row = {"price_trend_12": -3, "market_prices": {"WHEAT": 20}}
        self.assertEqual(value(row, "price_trend_12"), -3.0)
        self.assertEqual(value(row, "price_WHEAT"), 20.0)


if __name__ == "__main__":
    unittest.main()
