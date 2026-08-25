"""Tests for the versioned extended mixed-variable genome."""

import random
import sys
import unittest
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evolve_extended_policy import (
    ECONOMIC_GOOSE_SEED, EXTENDED_BASELINE, ExtendedGenome,
    crossover, mutate, repair, run_ga, to_policy,
)
from experiment_agents.ga_extended_smoke_7001 import (
    GA_EXTENDED_SMOKE_7001_POLICY,
)


class ExtendedEvolutionTests(unittest.TestCase):
    def test_repair_enforces_cross_component_constraints(self):
        invalid = replace(
            EXTENDED_BASELINE, wheat_plots=20, carrot_plots=20,
            max_hands=10, minimum_price_ratio=9.0,
            fertilizer_enabled=False, fertilizer_stock=4,
            goose_enabled=False, goose_count=3,
        )
        fixed = repair(invalid)
        self.assertLessEqual(fixed.wheat_plots + fixed.carrot_plots, 8)
        self.assertEqual(fixed.max_hands, 4)
        self.assertEqual(fixed.minimum_price_ratio, 1.5)
        self.assertEqual(fixed.fertilizer_stock, 0)
        self.assertEqual(fixed.goose_count, 0)

    def test_policy_mapping_covers_all_new_components(self):
        policy = to_policy(ECONOMIC_GOOSE_SEED)
        self.assertEqual(policy.max_hands_per_day, 3)
        self.assertEqual(policy.selling.minimum_price_ratio, 0.9)
        self.assertTrue(policy.fertilizer.enabled)
        self.assertEqual(policy.fertilizer.max_stock, 1)
        self.assertEqual(policy.animal.target_count, 1)

    def test_extended_mutation_is_reproducible_and_repaired(self):
        first = mutate(ECONOMIC_GOOSE_SEED, random.Random(12), 0.5)
        second = mutate(ECONOMIC_GOOSE_SEED, random.Random(12), 0.5)
        self.assertEqual(first, second)
        self.assertEqual(first, repair(first))

    def test_crossover_preserves_extended_genome_type(self):
        child = crossover(EXTENDED_BASELINE, ECONOMIC_GOOSE_SEED,
                          random.Random(3))
        self.assertIsInstance(child, ExtendedGenome)

    def test_ga_cache_and_elitism_work_with_fake_evaluator(self):
        best, result, history = run_ga(
            population_size=3, generations=2, mutation_rate=0.2,
            rng=random.Random(5),
            evaluator=lambda genome: {"fitness": float(genome.max_hands)},
        )
        self.assertEqual(result["fitness"], float(best.max_hands))
        self.assertEqual(len(history), 2)

    def test_frozen_smoke_wrapper_matches_discovered_genome(self):
        policy = GA_EXTENDED_SMOKE_7001_POLICY
        self.assertEqual(
            [(crop.crop, crop.target_plots, crop.harvest_age_days)
             for crop in policy.crops],
            [("WHEAT", 4, 2), ("CARROT", 4, 3)],
        )
        self.assertEqual(policy.last_hiring_day, 27)
        self.assertFalse(policy.fertilizer.enabled)
        self.assertEqual(policy.animal.target_count, 1)


if __name__ == "__main__":
    unittest.main()
