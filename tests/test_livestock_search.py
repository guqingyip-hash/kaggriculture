"""Schema and propagation tests for overnight livestock data genomes."""

import unittest

from farm_agent.economics import market_actions
from farm_agent.livestock_search import LivestockGenome, livestock_policy, repair_livestock_genome


class LivestockSearchTests(unittest.TestCase):
    def test_policy_preserves_every_repaired_gene(self):
        genome = LivestockGenome(7, 9, 10, 11, 1700, 3, 6, 12, 15, 5)
        policy = livestock_policy(genome)
        self.assertEqual([plan.target_count for plan in policy.animals], [7, 9])
        self.assertTrue(all(plan.last_purchase_day == 10 for plan in policy.animals))
        self.assertTrue(all(plan.feed_reserve_days == 5 for plan in policy.animals))
        self.assertEqual(policy.max_hands_per_day, 11)
        self.assertEqual(policy.operating_cash_reserve, 1700)
        self.assertEqual(policy.land.target_quadrants, 3)
        self.assertEqual(policy.land.earliest_purchase_day, 6)
        self.assertEqual([plan.target_plots for plan in policy.crops], [12, 15])

    def test_feed_gene_controls_market_reserve(self):
        policy = livestock_policy(LivestockGenome(3, 4, 10, 7, 400, 2, 2, 4, 4, 5))
        orders = market_actions(
            money=100000, shed={}, seeds={}, tiles=[[None]], day=1, policy=policy,
        )
        self.assertIn(["BUY_PRODUCT", "WHEAT", 5 * (3 + 4)], orders)

    def test_repair_keeps_population_within_declared_bounds(self):
        repaired = repair_livestock_genome(LivestockGenome(99, -1, 0, 99, -1, 9, 0, 99, 99, 0))
        self.assertLessEqual(repaired.cows, 12)
        self.assertGreaterEqual(repaired.sheep, 3)
        self.assertLessEqual(repaired.wheat_plots + repaired.melon_plots, repaired.target_quadrants * 25)
