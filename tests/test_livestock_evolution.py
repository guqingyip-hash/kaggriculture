"""Tests for the executable livestock EA boundary."""

import unittest
import random

from farm_agent.livestock_search import LivestockGenome, livestock_policy
from scripts.evolve_livestock_policy import crossover, mutate, robust_metrics


class LivestockEvolutionTests(unittest.TestCase):
    def test_metrics_reward_wins_and_charge_lower_tail(self):
        metrics = robust_metrics([100.0, 50.0, -20.0, -40.0, 80.0])
        self.assertLess(metrics["fitness"], metrics["mean_margin"])
        self.assertEqual(metrics["worst_20pct_mean"], -40.0)

    def test_genetic_operators_return_repaired_executable_genomes(self):
        first = LivestockGenome(8, 6, 11, 12, 800, 3, 2, 8, 12, 3)
        second = LivestockGenome(5, 10, 8, 9, 1600, 2, 5, 12, 16, 4)
        rng = random.Random(7)
        child = crossover(first, second, rng)
        changed = mutate(child, rng, rate=1.0)
        policy = livestock_policy(changed)
        self.assertEqual(len(policy.animals), 2)
        self.assertTrue(all(plan.buy_feed for plan in policy.animals))
        self.assertEqual(policy.global_task_scheduling, True)


if __name__ == "__main__":
    unittest.main()
