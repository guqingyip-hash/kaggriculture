"""Unit tests for mixed-variable evolutionary search components."""

import random
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evolve_policy import (
    BASELINE_GENOME,
    Genome,
    crossover,
    mutate,
    repair,
    robust_fitness,
    to_policy,
)
from experiment_agents.ga_smoke_candidate import GA_SMOKE_POLICY
from experiment_agents.ga_robust_3102 import GA_ROBUST_3102_POLICY
from experiment_agents.ga_robust_3103 import GA_ROBUST_3103_POLICY


class EvolutionTests(unittest.TestCase):
    def test_repair_enforces_plot_and_timing_constraints(self):
        repaired = repair(Genome(10, -3, 9, 0, 29, 29, "INVALID"))
        self.assertGreaterEqual(repaired.wheat_plots + repaired.carrot_plots, 2)
        self.assertLessEqual(repaired.wheat_plots + repaired.carrot_plots, 8)
        self.assertIn(repaired.wheat_harvest_day, range(2, 5))
        self.assertIn(repaired.carrot_harvest_day, range(2, 4))
        self.assertLessEqual(repaired.wheat_stop_day, 29 - repaired.wheat_harvest_day)
        self.assertLessEqual(repaired.carrot_stop_day, 29 - repaired.carrot_harvest_day)

    def test_baseline_genome_builds_mixed_policy(self):
        policy = to_policy(BASELINE_GENOME)
        self.assertEqual([plan.crop for plan in policy.crops], ["WHEAT", "CARROT"])
        self.assertEqual([plan.target_plots for plan in policy.crops], [2, 2])

    def test_crossover_and_mutation_are_reproducible(self):
        other = Genome(5, 1, 2, 2, 20, 20, "CARROT_FIRST")
        first = mutate(crossover(BASELINE_GENOME, other, random.Random(7)), random.Random(8), 0.5)
        second = mutate(crossover(BASELINE_GENOME, other, random.Random(7)), random.Random(8), 0.5)
        self.assertEqual(first, second)

    def test_smoke_candidate_wrapper_matches_reported_genome(self):
        self.assertEqual([plan.crop for plan in GA_SMOKE_POLICY.crops],
                         ["CARROT", "WHEAT"])
        self.assertEqual([plan.target_plots for plan in GA_SMOKE_POLICY.crops], [4, 4])
        self.assertEqual([plan.harvest_age_days for plan in GA_SMOKE_POLICY.crops], [3, 2])

    def test_robust_fitness_penalizes_a_brittle_policy(self):
        stable = robust_fitness([60.0] * 10)
        brittle = robust_fitness([-300.0, -300.0] + [160.0] * 8)

        self.assertGreater(brittle["mean_difference"], stable["mean_difference"])
        self.assertLess(brittle["fitness"], stable["fitness"])
        self.assertEqual(brittle["worst_20pct_mean_difference"], -300.0)

    def test_robust_finalist_wrappers_match_reported_genomes(self):
        self.assertEqual(
            [(plan.crop, plan.target_plots, plan.harvest_age_days, plan.last_planting_day)
             for plan in GA_ROBUST_3102_POLICY.crops],
            [("WHEAT", 4, 4, 24), ("CARROT", 2, 2, 25)],
        )
        self.assertEqual(
            [(plan.crop, plan.target_plots, plan.harvest_age_days, plan.last_planting_day)
             for plan in GA_ROBUST_3103_POLICY.crops],
            [("CARROT", 4, 3, 26), ("WHEAT", 4, 2, 24)],
        )


if __name__ == "__main__":
    unittest.main()
