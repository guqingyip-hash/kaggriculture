from __future__ import annotations

from dataclasses import asdict
import unittest

from farm_agent.llm_genome_patch import (
    apply_llm_execution_patch,
    apply_llm_genome_patch,
    apply_llm_phase_patch,
    validate_experiment_budget_patch,
    validate_search_space_patch,
)
from farm_agent.unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2


class LLMGenomePatchTests(unittest.TestCase):
    def test_bounded_macro_patch_produces_an_executable_fixed_executor_genome(self) -> None:
        base = {**asdict(BASELINE_UNIFIED_GENOME_V2), "target_cows": 6, "executor_profile": "E6_reservation_workload"}
        candidate, artifact = apply_llm_genome_patch(base, {
            "target_cows": 9,
            "strawberry_minimum_price_ratio": 0.25,
            "minimum_cash_after_land": 1_000,
        })
        self.assertEqual(candidate.target_cows, 9)
        self.assertEqual(candidate.executor_profile, "E2_transport_chain")
        self.assertEqual(artifact["changed_fields"]["target_cows"]["from"], 6)

    def test_forbidden_or_unbounded_patch_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            apply_llm_genome_patch(BASELINE_UNIFIED_GENOME_V2, {"executor_profile": "E6_reservation_workload"})
        with self.assertRaises(ValueError):
            apply_llm_genome_patch(BASELINE_UNIFIED_GENOME_V2, {"target_cows": 12})

    def test_phase_patch_cannot_modify_macro_or_execution_fields(self) -> None:
        candidate, artifact = apply_llm_phase_patch(
            BASELINE_UNIFIED_GENOME_V2,
            {"endgame_horizon": 4, "cash_to_hire_threshold": 1_000},
        )
        self.assertEqual(candidate.endgame_horizon, 4)
        self.assertIn("cash_to_hire_threshold", artifact["changed_fields"])
        with self.assertRaises(ValueError):
            apply_llm_phase_patch(BASELINE_UNIFIED_GENOME_V2, {"target_cows": 4})

    def test_execution_patch_is_separate_and_budget_is_bounded(self) -> None:
        candidate, artifact = apply_llm_execution_patch(
            BASELINE_UNIFIED_GENOME_V2,
            {"executor_profile": "E6_reservation_workload", "persistent_task_bonus": 80.0},
        )
        self.assertEqual(candidate.executor_profile, "E6_reservation_workload")
        self.assertIn("executor_profile", artifact["changed_fields"])
        self.assertEqual(
            validate_experiment_budget_patch({"execution_r2_seed_count": 40, "rollout_workers": 8}),
            {"execution_r2_seed_count": 40, "rollout_workers": 8},
        )
        with self.assertRaises(ValueError):
            validate_experiment_budget_patch({"rollout_workers": 99})

    def test_same_value_patch_is_rejected_as_a_noop(self) -> None:
        with self.assertRaisesRegex(ValueError, "actual change"):
            apply_llm_genome_patch(
                BASELINE_UNIFIED_GENOME_V2,
                {"target_cows": BASELINE_UNIFIED_GENOME_V2.target_cows},
            )
        with self.assertRaisesRegex(ValueError, "actual change"):
            apply_llm_phase_patch(
                BASELINE_UNIFIED_GENOME_V2,
                {"endgame_horizon": BASELINE_UNIFIED_GENOME_V2.endgame_horizon},
            )
        with self.assertRaisesRegex(ValueError, "actual change"):
            apply_llm_execution_patch(
                BASELINE_UNIFIED_GENOME_V2,
                {"executor_profile": BASELINE_UNIFIED_GENOME_V2.executor_profile},
            )

    def test_search_space_patch_expands_or_contracts_one_named_scope(self) -> None:
        proposal = validate_search_space_patch({
            "mode": "expand",
            "gene_groups": ["livestock", "phase_control"],
            "experiment_budget": {"macro_r1_candidates": 1_500},
        })
        self.assertEqual(proposal["mode"], "expand")
        self.assertEqual(proposal["gene_groups"], ["livestock", "phase_control"])
        with self.assertRaises(ValueError):
            validate_search_space_patch({"mode": "expand", "gene_groups": ["arbitrary_code"]})
