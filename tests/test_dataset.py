"""Tests for dataset serialization and leakage-resistant partitions."""

import unittest

from farm_agent.dataset import partition_axes, stable_partition
from scripts.evaluate import MODERN_OPPONENTS, OPPONENT_CHOICES


class DatasetTests(unittest.TestCase):
    def test_partition_is_stable(self):
        self.assertEqual(stable_partition("seed:42"), stable_partition("seed:42"))

    def test_strict_partition_never_weakens_any_axis(self):
        result = partition_axes(
            seed=42, opponent="modern", town_signature="BAKERY:1"
        )
        if "test" in {
            result["seed_partition"], result["opponent_partition"],
            result["town_partition"],
        }:
            self.assertEqual(result["strict_partition"], "test")

    def test_modern_pool_is_registered_and_diverse(self):
        self.assertGreaterEqual(len(MODERN_OPPONENTS), 8)
        self.assertTrue(set(MODERN_OPPONENTS).issubset(OPPONENT_CHOICES))
        self.assertIn("modern_town_demand", MODERN_OPPONENTS)
        self.assertIn("modern_market_scarcity", MODERN_OPPONENTS)


if __name__ == "__main__":
    unittest.main()
