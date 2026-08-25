"""Tests for the staged multi-component experiment design."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.sweep_components import (
    ComponentVariant,
    build_variants,
    rank_variants,
    to_policy,
)


class ComponentSweepTests(unittest.TestCase):
    def test_matrix_contains_30_unique_combinations(self):
        variants = build_variants()
        self.assertEqual(len(variants), 30)
        self.assertEqual(len(set(variants)), 30)

    def test_variant_combines_crop_and_worker_components(self):
        variant = ComponentVariant("FAST_8", 3, 20, 800)
        policy = to_policy(variant)
        self.assertEqual([crop.crop for crop in policy.crops],
                         ["CARROT", "WHEAT"])
        self.assertEqual(sum(crop.target_plots for crop in policy.crops), 8)
        self.assertEqual(policy.max_hands_per_day, 3)
        self.assertEqual(policy.last_hiring_day, 20)
        self.assertEqual(policy.minimum_cash_after_hire, 800)

    def test_ranking_uses_robust_fitness(self):
        variants = [
            ComponentVariant("ROBUST_6", 0, 25),
            ComponentVariant("ROBUST_6", 1, 25),
        ]

        def evaluator(policy):
            return {
                "fitness": float(policy.max_hands_per_day),
                "mean_score": 0.0,
            }

        ranked = rank_variants(variants, evaluator)
        self.assertEqual(ranked[0]["variant"]["max_hands"], 1)


if __name__ == "__main__":
    unittest.main()

