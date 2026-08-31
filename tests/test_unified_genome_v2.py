"""V2 schema tests: every newly introduced control must alter real behaviour."""

import unittest
from dataclasses import asdict

from farm_agent.economics import market_actions
from farm_agent.execution_profiles import EXECUTION_PROFILES, get_execution_profile
from farm_agent.unified_genome_v2 import (
    BASELINE_UNIFIED_GENOME_V2,
    UnifiedPolicyGenomeV2,
    repair_unified_genome_v2,
    unified_policy_v2,
)


def _tiles():
    return [[None for _ in range(5)] for _ in range(5)]


class UnifiedGenomeV2Tests(unittest.TestCase):
    def test_livestock_timing_and_cap_reach_real_market_orders(self):
        values = {
            **asdict(BASELINE_UNIFIED_GENOME_V2),
            "target_cows": 6,
            "animal_purchase_start_day": 4,
            "animal_purchase_last_day": 12,
            "animal_max_daily_purchase": 2,
            "animal_min_cash_after_purchase": 1_000,
        }
        policy = unified_policy_v2(UnifiedPolicyGenomeV2(**values))
        before = market_actions(
            money=5_000, shed={}, seeds={}, tiles=_tiles(), day=3, policy=policy,
        )
        self.assertFalse(any(order[:2] == ["BUY_ANIMAL", "COW"] for order in before))
        orders = market_actions(
            money=5_000, shed={}, seeds={}, tiles=_tiles(), day=4, policy=policy,
            animal_purchases_today={"COW": 1},
        )
        cow_orders = [order for order in orders if order[:2] == ["BUY_ANIMAL", "COW"]]
        self.assertEqual(cow_orders, [["BUY_ANIMAL", "COW", 1]])

    def test_product_price_thresholds_are_independent(self):
        values = {
            **asdict(BASELINE_UNIFIED_GENOME_V2),
            "liquidate_day": 29,
            "shed_pressure_limit": 100,
            "strawberry_minimum_price_ratio": 1.2,
            "melon_minimum_price_ratio": 0.8,
        }
        policy = unified_policy_v2(UnifiedPolicyGenomeV2(**values))
        orders = market_actions(
            money=3_000, shed={"STRAWBERRY": 2, "MELON": 2}, seeds={},
            tiles=_tiles(), day=10, policy=policy,
            prices={"STRAWBERRY": 120, "MELON": 250},
        )
        self.assertNotIn(["SELL", "STRAWBERRY", 2], orders)
        self.assertIn(["SELL", "MELON", 2], orders)

    def test_land_and_cash_controls_do_not_alias_hiring_control(self):
        values = {
            **asdict(BASELINE_UNIFIED_GENOME_V2),
            "minimum_cash_after_hire": 500,
            "operating_cash_reserve": 1_700,
            "minimum_productive_occupancy": 0.75,
            "seed_budget_after_purchase": 900,
        }
        policy = unified_policy_v2(UnifiedPolicyGenomeV2(**values))
        self.assertEqual(policy.minimum_cash_after_hire, 500)
        self.assertEqual(policy.operating_cash_reserve, 1_700)
        self.assertEqual(policy.land.minimum_productive_occupancy, 0.75)
        self.assertEqual(policy.land.seed_budget_after_purchase, 900)

    def test_all_execution_profiles_are_registered_and_effective(self):
        policy = unified_policy_v2(BASELINE_UNIFIED_GENOME_V2)
        for profile_id in EXECUTION_PROFILES:
            effective = get_execution_profile(profile_id).prepare_policy(policy)
            self.assertIsNotNone(effective.execution)
        self.assertFalse(get_execution_profile("E0_local").prepare_policy(policy).global_task_scheduling)
        self.assertTrue(get_execution_profile("E3_quadrant_workload").prepare_policy(policy).quadrant_scheduling)

    def test_repair_normalizes_temporal_ranges_and_profile(self):
        values = {**asdict(BASELINE_UNIFIED_GENOME_V2), "animal_purchase_start_day": 20,
                  "animal_purchase_last_day": 2, "executor_profile": "not-a-profile"}
        repaired = repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))
        self.assertGreaterEqual(repaired.animal_purchase_last_day, repaired.animal_purchase_start_day)
        self.assertIn(repaired.executor_profile, EXECUTION_PROFILES)


if __name__ == "__main__":
    unittest.main()
