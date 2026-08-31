from dataclasses import replace
import unittest

from farm_agent.policy_diversity import audit_population_diversity
from farm_agent.route_feasibility import assess_route_feasibility
from farm_agent.unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2, genome_dict_v2


class PopulationAuditTests(unittest.TestCase):
    def test_diversity_reports_exact_duplicate(self) -> None:
        baseline = genome_dict_v2(BASELINE_UNIFIED_GENOME_V2)
        changed = genome_dict_v2(replace(BASELINE_UNIFIED_GENOME_V2, target_cows=3))
        report = audit_population_diversity([baseline, baseline, changed])
        self.assertEqual(report["exact_duplicate_rows"], 1)
        self.assertEqual(report["unique_genomes"], 2)

    def test_feasibility_separates_structural_and_soft_pressure(self) -> None:
        impossible = replace(
            BASELINE_UNIFIED_GENOME_V2, strawberry_plots=3, crop_stop_day=25,
            liquidate_day=26, target_cows=12, animal_purchase_start_day=10,
            animal_purchase_last_day=10, animal_max_daily_purchase=1,
        )
        report = assess_route_feasibility(impossible)
        codes = {flag["code"] for flag in report["structural_flags"]}
        pressure_codes = {flag["code"] for flag in report["pressure_flags"]}
        self.assertIn("late_crop_stop_window", pressure_codes)
        self.assertIn("animal_purchase_window_too_short", codes)
        self.assertFalse(report["structural_ok"])


if __name__ == "__main__":
    unittest.main()
