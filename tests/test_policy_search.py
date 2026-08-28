"""Tests for the constrained offline EA policy search space."""

import random
import unittest
from pathlib import Path
from unittest.mock import patch

from farm_agent.policy_search import (BASELINE_GENOME, PolicyGenome, SearchContext,
                                      initial_population, mechanistic_proxy_fitness,
                                      mutate, ranked_population, repair, to_policy)
from scripts.evaluate_policy_population import completed_ranks, select_population_rows


class PolicySearchTests(unittest.TestCase):
    def test_repair_enforces_capacity_and_bounds(self):
        genome = repair(PolicyGenome(80, 80, 80, 99, -100, 99, 0, 0, 9.0, 0))
        self.assertLessEqual(genome.melon_plots + genome.tomato_plots + genome.strawberry_plots,
                             genome.target_quadrants * 25)
        self.assertLessEqual(genome.max_hands, 10)
        self.assertGreaterEqual(genome.operating_cash_reserve, 0)

    def test_policy_mapping_preserves_controls(self):
        policy = to_policy(BASELINE_GENOME)
        self.assertEqual(policy.max_hands_per_day, 8)
        self.assertEqual(policy.land.target_quadrants, 2)
        self.assertTrue(policy.global_task_scheduling)

    def test_population_is_reproducible_and_unique(self):
        first = initial_population(80, random.Random(7))
        self.assertEqual(first, initial_population(80, random.Random(7)))
        self.assertEqual(len(first), len(set(first)))

    def test_proxy_is_finite_and_population_is_ranked(self):
        self.assertIsInstance(mechanistic_proxy_fitness(BASELINE_GENOME, SearchContext()), float)
        ranked = ranked_population(40, ea_seed=9)
        self.assertEqual(len(ranked), 40)
        self.assertGreaterEqual(ranked[0][1], ranked[-1][1])

    def test_mutation_is_repaired(self):
        genome = mutate(BASELINE_GENOME, random.Random(3), rate=1.0)
        self.assertEqual(genome, repair(genome))

    def test_stratified_rank_selection_preserves_requested_order(self):
        rows = [{"rank": rank} for rank in (1, 2, 5, 8)]
        selected = select_population_rows(rows, top_k=None, ranks="8,1,5")
        self.assertEqual([row["rank"] for row in selected], [8, 1, 5])

    def test_rank_selection_rejects_missing_or_ambiguous_request(self):
        rows = [{"rank": rank} for rank in (1, 2)]
        with self.assertRaises(ValueError):
            select_population_rows(rows, top_k=None, ranks="3")
        with self.assertRaises(ValueError):
            select_population_rows(rows, top_k=1, ranks="1")

    def test_completed_ranks_supports_resuming_partial_jsonl(self):
        output = Path("labels.jsonl")
        with patch.object(Path, "exists", return_value=True), patch.object(
            Path,
            "read_text",
            return_value='{"rank_by_proxy": 1}\n{"rank_by_proxy": 8}\n',
        ):
            self.assertEqual(completed_ranks(output), {1, 8})


if __name__ == "__main__":
    unittest.main()
