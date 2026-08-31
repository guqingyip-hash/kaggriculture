from dataclasses import replace
import unittest

from farm_agent.staged_capacity_v5 import StagedCapacityGenomeV5, compile_staged_capacity_v5, repair_staged_capacity_v5, staged_genome_v5_dict, staged_genome_v5_from_dict
from farm_agent.unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2


class StagedCapacityV5Tests(unittest.TestCase):
    def setUp(self) -> None:
        base = replace(BASELINE_UNIFIED_GENOME_V2, wheat_plots=10, melon_plots=10, target_cows=8, target_sheep=2, crop_stop_day=18, liquidate_day=27)
        self.genome = StagedCapacityGenomeV5(base, 6, 16, 3, 2, 7, 6, 12, 400)

    def test_stage_caps_change_real_policy_targets(self) -> None:
        stages = {stage.name: stage for stage in compile_staged_capacity_v5(self.genome).stages}
        self.assertEqual(sum(plan.target_plots for plan in stages["bootstrap_capacity"].policy.crops), 6)
        self.assertEqual(sum(plan.target_count for plan in stages["animal_ramp_one"].policy.animals), 2)
        self.assertEqual(sum(plan.target_count for plan in stages["animal_ramp_two"].policy.animals), 6)
        self.assertEqual(sum(plan.target_count for plan in stages["compound_production"].policy.animals), 10)
        self.assertTrue(all(plan.minimum_cash_after_purchase >= 400 for plan in stages["animal_ramp_one"].policy.animals))

    def test_repair_and_roundtrip_are_schema_stable(self) -> None:
        repaired = repair_staged_capacity_v5(replace(self.genome, bootstrap_crop_target=99, production_crop_target=-1, animal_ramp_1_target=99))
        self.assertEqual(repaired.bootstrap_crop_target, 40)
        self.assertEqual(repaired.production_crop_target, 40)
        self.assertEqual(repaired.animal_ramp_1_target, 10)
        self.assertEqual(staged_genome_v5_from_dict(staged_genome_v5_dict(repaired)), repaired)


if __name__ == "__main__":
    unittest.main()
