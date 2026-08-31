from __future__ import annotations

from dataclasses import asdict
import unittest

from farm_agent.llm_genome_patch import apply_llm_genome_patch
from farm_agent.unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2


class LLMGenomePatchTests(unittest.TestCase):
    def test_bounded_macro_patch_produces_an_executable_fixed_executor_genome(self) -> None:
        base = {**asdict(BASELINE_UNIFIED_GENOME_V2), "target_cows": 6, "executor_profile": "E6_reservation_workload"}
        candidate, artifact = apply_llm_genome_patch(base, {
            "target_cows": 9,
            "market_hold_condition": 0.25,
            "cash_to_land_threshold": 1_000,
        })
        self.assertEqual(candidate.target_cows, 9)
        self.assertEqual(candidate.executor_profile, "E2_transport_chain")
        self.assertEqual(artifact["changed_fields"]["target_cows"]["from"], 6)

    def test_forbidden_or_unbounded_patch_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            apply_llm_genome_patch(BASELINE_UNIFIED_GENOME_V2, {"executor_profile": "E6_reservation_workload"})
        with self.assertRaises(ValueError):
            apply_llm_genome_patch(BASELINE_UNIFIED_GENOME_V2, {"target_cows": 12})
