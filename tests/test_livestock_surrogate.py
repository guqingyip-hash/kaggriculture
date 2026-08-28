"""Small contract tests for leakage-resistant livestock surrogate utilities."""

import unittest

import numpy as np

from scripts.fit_livestock_surrogate import (
    expanded_feature_names, expanded_vector, fit_ridge, metrics, split_name,
)


class LivestockSurrogateTests(unittest.TestCase):
    def test_split_is_by_genome_identity(self):
        self.assertEqual(split_name(10), "test")
        self.assertEqual(split_name(11), "validation")
        self.assertEqual(split_name(12), "train")

    def test_ridge_learns_an_intercept(self):
        X = np.array([[0.0], [1.0], [2.0], [3.0]])
        y = np.array([10.0, 12.0, 14.0, 16.0])
        model = fit_ridge(X, y, 0.0)
        self.assertAlmostEqual(float(model["intercept"]), 13.0, places=6)
        self.assertGreater(float(model["weights"][0]), 0.0)

    def test_metrics_include_ranking_signal(self):
        report = metrics(np.array([1.0, 2.0, 3.0]), np.array([1.1, 2.1, 3.1]))
        self.assertGreater(report["spearman"], 0.9)

    def test_quadratic_expansion_is_deterministic(self):
        genome = {
            "cows": 4, "sheep": 5, "animal_purchase_last_day": 8,
            "max_hands": 9, "operating_cash_reserve": 800,
            "target_quadrants": 2, "land_start_day": 4,
            "wheat_plots": 8, "melon_plots": 10, "feed_reserve_days": 3,
        }
        self.assertEqual(len(expanded_feature_names(2)), len(expanded_vector(genome, 2)))
