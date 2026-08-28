"""Tests for the offline fitted-surrogate contract."""

import unittest

from dataclasses import asdict, replace

from farm_agent.policy_search import BASELINE_GENOME
from scripts.policy_surrogate import FEATURE_NAMES, feature_vector, fit_ridge, predict


class PolicySurrogateTests(unittest.TestCase):
    def setUp(self):
        first = asdict(BASELINE_GENOME)
        second = asdict(replace(BASELINE_GENOME, max_hands=4, melon_plots=12))
        third = asdict(replace(BASELINE_GENOME, target_quadrants=1, strawberry_plots=4))
        self.rows = [
            {"genome": first, "realized_fitness": 100.0},
            {"genome": second, "realized_fitness": 50.0},
            {"genome": third, "realized_fitness": 25.0},
        ]

    def test_fit_and_predict_are_finite(self):
        model = fit_ridge(self.rows, ridge_lambda=1.0)
        value = predict(model, self.rows[0]["genome"])
        self.assertIsInstance(value, float)
        self.assertEqual(tuple(model["schema"]), FEATURE_NAMES)

    def test_proxy_only_label_is_rejected(self):
        with self.assertRaises(ValueError):
            fit_ridge([{"genome": self.rows[0]["genome"], "proxy_fitness": 1.0}])

    def test_schema_mismatch_fails_closed(self):
        model = fit_ridge(self.rows)
        bad = dict(self.rows[0]["genome"])
        bad.pop("max_hands")
        with self.assertRaises(ValueError):
            predict(model, bad)

    def test_feature_vector_has_fixed_length(self):
        self.assertEqual(len(feature_vector(self.rows[0]["genome"])), len(FEATURE_NAMES))


if __name__ == "__main__":
    unittest.main()
