"""The compiler must preserve a complete route and never require opponent data."""

import unittest
from dataclasses import asdict

from farm_agent.strategy_compiler import compile_strategy
from farm_agent.unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2, UnifiedPolicyGenomeV2


class StrategyCompilerTests(unittest.TestCase):
    def test_compiler_covers_every_episode_day_and_exposes_readable_stages(self):
        genome = UnifiedPolicyGenomeV2(**{
            **asdict(BASELINE_UNIFIED_GENOME_V2),
            "target_cows": 4, "animal_purchase_start_day": 5,
            "animal_purchase_last_day": 10, "liquidate_day": 26,
        })
        strategy = compile_strategy(genome)
        self.assertEqual(strategy.executor_id, "E2_transport_chain")
        self.assertEqual(strategy.stages[0].name, "bootstrap_cashflow")
        self.assertEqual(strategy.stages[-1].name, "recovery_and_liquidation")
        self.assertTrue(all("Intent:" in line for line in strategy.describe()))
        days = set()
        for stage in strategy.stages:
            days.update(range(stage.min_day, stage.max_day + 1))
        self.assertEqual(days, set(range(30)))

    def test_bootstrap_blocks_animals_and_recovery_blocks_new_animal_purchases(self):
        genome = UnifiedPolicyGenomeV2(**{
            **asdict(BASELINE_UNIFIED_GENOME_V2),
            "target_cows": 4, "animal_purchase_start_day": 5,
            "animal_purchase_last_day": 10, "liquidate_day": 26,
        })
        stages = compile_strategy(genome).stages
        self.assertEqual(stages[0].policy.animals, ())
        self.assertTrue(all(plan.last_purchase_day == 0 for plan in stages[-1].policy.animals))


if __name__ == "__main__":
    unittest.main()
