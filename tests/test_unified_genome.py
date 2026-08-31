"""Contract tests for the unified genome-to-behavior boundary."""

import unittest

from farm_agent.unified_genome import BASELINE_UNIFIED_GENOME, UnifiedPolicyGenome, crossover_unified_genome, mutate_unified_genome, repair_unified_genome, unified_policy
import random


class UnifiedGenomeTests(unittest.TestCase):
    def test_zero_targets_disable_animals_without_removing_schema(self):
        policy = unified_policy(BASELINE_UNIFIED_GENOME)
        self.assertEqual(policy.animals, ())
        self.assertEqual([plan.crop for plan in policy.crops], ["TOMATO", "STRAWBERRY", "MELON"])

    def test_active_genes_propagate_to_real_policy_components(self):
        values = {**BASELINE_UNIFIED_GENOME.__dict__, "target_cows": 4, "target_sheep": 3,
                  "feed_reserve_days": 5, "enable_fertilizer": True,
                  "fertilizer_max_stock": 2, "fertilize_melon": True,
                  "transport_priority": True, "value_gated_chains": True}
        policy = unified_policy(UnifiedPolicyGenome(**values))
        self.assertEqual([plan.target_count for plan in policy.animals], [4, 3])
        self.assertTrue(all(plan.buy_feed for plan in policy.animals))
        self.assertEqual(policy.fertilizer.target_crops, ("MELON",))
        self.assertTrue(policy.execution.transport_priority)
        self.assertTrue(policy.execution.value_gated_chains)

    def test_repair_respects_land_capacity(self):
        values = {**BASELINE_UNIFIED_GENOME.__dict__, "target_quadrants": 1,
                  "wheat_plots": 50, "carrot_plots": 50, "tomato_plots": 50,
                  "strawberry_plots": 50, "melon_plots": 50}
        repaired = repair_unified_genome(UnifiedPolicyGenome(**values))
        self.assertLessEqual(sum(getattr(repaired, f"{crop.lower()}_plots") for crop in ("WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON")), 25)

    def test_ea_operators_keep_genomes_executable(self):
        rng = random.Random(7)
        child = crossover_unified_genome(BASELINE_UNIFIED_GENOME, BASELINE_UNIFIED_GENOME, rng)
        policy = unified_policy(mutate_unified_genome(child, rng, rate=1.0))
        self.assertIsNotNone(policy.execution)


if __name__ == "__main__":
    unittest.main()
