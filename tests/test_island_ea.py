"""Tests for island topology, complete-genome migration and fixed E."""

import unittest
from dataclasses import asdict

from farm_agent.island_ea import (
    EXECUTION_CONTROL_FIELDS, ISLAND_NAMES, MACRO_CONTROL_FIELDS,
    PHASE_CONTROL_FIELDS, IslandPopulationManager,
    select_variation_quota_rows, variation_policy_by_name,
)
from farm_agent.unified_genome_v2 import (
    BASELINE_UNIFIED_GENOME_V2,
    UnifiedPolicyGenomeV2,
    unified_genome_v2_from_dict,
)


class IslandEATests(unittest.TestCase):
    def test_initial_population_has_four_islands_and_fixed_executor(self):
        manager = IslandPopulationManager(fixed_executor="E2_transport_chain")
        rows = manager.initial_population(20, seed=123)

        self.assertEqual(len(rows), 20)
        self.assertEqual({row["island_id"] for row in rows}, set(ISLAND_NAMES))
        self.assertEqual(
            {row["genome"]["executor_profile"] for row in rows},
            {"E2_transport_chain"},
        )
        self.assertEqual([row["genome_id"] for row in rows], list(range(20)))
        for row in rows:
            unified_genome_v2_from_dict(row["genome"])

    def test_next_population_keeps_island_quotas_and_complete_genomes(self):
        manager = IslandPopulationManager(fixed_executor="E2_transport_chain")
        initial = manager.initial_population(20, seed=123)
        labels = []
        for row in initial:
            labels.append({
                **row,
                "final_score": 1_000 + row["genome_id"],
                "score_difference": 1_000 + row["genome_id"],
            })
        next_rows = manager.next_population(
            labels, size=20, seed=456, generation=1, migration_count=1,
        )

        self.assertEqual(len(next_rows), 20)
        self.assertEqual({row["island_id"] for row in next_rows}, set(ISLAND_NAMES))
        self.assertEqual(
            {row["genome"]["executor_profile"] for row in next_rows},
            {"E2_transport_chain"},
        )
        self.assertTrue(any(
            row["source_arm"] == "island_migration_complete_genome"
            for row in next_rows
        ))
        for row in next_rows:
            genome = unified_genome_v2_from_dict(row["genome"])
            self.assertEqual(asdict(genome), row["genome"])

    def test_validated_llm_proposal_is_seeded_into_transfer_island(self):
        proposal = UnifiedPolicyGenomeV2(**{
            **asdict(BASELINE_UNIFIED_GENOME_V2), "target_cows": 4,
        })
        rows = IslandPopulationManager().initial_population(
            20, seed=55, proposal_genomes=[proposal],
        )
        seeded = [row for row in rows if row["source_arm"] == "llm_validated_genome_patch"]
        self.assertEqual(len(seeded), 1)
        self.assertEqual(seeded[0]["island_id"], "transfer")
        self.assertEqual(seeded[0]["genome"]["target_cows"], 4)

    def test_macro_population_keeps_phase_and_execution_fields_fixed(self):
        base = UnifiedPolicyGenomeV2(**{
            **asdict(BASELINE_UNIFIED_GENOME_V2),
            "cash_to_hire_threshold": 750,
            "transport_priority_from_day": 13,
            "productive_hours_per_unit": 26,
        })
        rows = IslandPopulationManager().macro_control_population(base, size=20, seed=91)
        self.assertEqual(len(rows), 20)
        fixed = set(PHASE_CONTROL_FIELDS + EXECUTION_CONTROL_FIELDS)
        self.assertTrue(set(MACRO_CONTROL_FIELDS).isdisjoint(fixed))
        for row in rows:
            values = row["genome"]
            for name in fixed:
                self.assertEqual(values[name], getattr(base, name), name)

    def test_surrogate_prefilter_preserves_variation_policy_quotas(self):
        policy = variation_policy_by_name("explore_v1")
        rows = IslandPopulationManager().macro_control_population(
            BASELINE_UNIFIED_GENOME_V2,
            size=100,
            seed=92,
            variation_policy=policy,
        )
        selected = select_variation_quota_rows(
            rows,
            size=100,
            policy=policy,
            score=lambda row: float(row["genome_id"]),
        )
        counts = {
            arm: sum(str(row["source_arm"]).endswith(arm) for row in selected)
            for arm in policy.quotas(100)
        }
        self.assertEqual(counts, policy.quotas(100))

    def test_phase_population_can_fill_a_large_single_parent_budget(self):
        rows = IslandPopulationManager().phase_control_population(
            BASELINE_UNIFIED_GENOME_V2,
            size=1_000,
            seed=93,
            variation_policy=variation_policy_by_name("balanced_v1"),
        )
        self.assertEqual(len(rows), 1_000)
        self.assertEqual(len({str(row["genome"]) for row in rows}), 1_000)


if __name__ == "__main__":
    unittest.main()
