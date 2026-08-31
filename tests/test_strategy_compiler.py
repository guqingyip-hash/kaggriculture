"""The compiler must preserve a complete route and never require opponent data."""

import unittest
from dataclasses import asdict

from farm_agent.economics import market_actions, should_hire
from farm_agent.strategy_compiler import compile_strategy
from farm_agent.state import AgentState
from farm_agent.unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2, UnifiedPolicyGenomeV2


def state(
    *, day: int, money: float, quadrants: tuple[str, ...] = ("NW",),
    shops: tuple[str, ...] = (),
) -> AgentState:
    return AgentState(
        player=0, tiles=[[None]], positions=[(0, 0)], inventories=[{}],
        seeds={}, shed={}, money=money, hires_today=0, day=day, hour=0,
        market_prices={}, market_inventory={}, unlocked_shops=shops,
        unlocked_quadrants=quadrants,
    )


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

    def test_phase_controller_waits_for_cash_and_never_regresses_after_commitment(self):
        genome = UnifiedPolicyGenomeV2(**{
            **asdict(BASELINE_UNIFIED_GENOME_V2),
            "target_cows": 4,
            "animal_purchase_start_day": 3,
            "animal_purchase_last_day": 8,
            "animal_min_cash_after_purchase": 2_500,
            "operating_cash_reserve": 1_000,
            "target_quadrants": 2,
            "minimum_cash_after_land": 2_000,
            "land_purchase_start_day": 4,
            "land_purchase_last_day": 8,
            "liquidate_day": 26,
        })
        strategy = compile_strategy(genome)
        self.assertEqual(strategy.decide(state(day=4, money=1_999)).name, "bootstrap_cashflow")
        self.assertEqual(strategy.decide(state(day=4, money=3_000)).name, "capital_setup")
        self.assertEqual(
            strategy.decide(state(day=5, money=100), prior_stage_index=1).name,
            "capital_setup",
        )
        self.assertEqual(strategy.decide(state(day=26, money=9_000), prior_stage_index=2).name, "recovery_and_liquidation")

    def test_phase_genes_change_hiring_market_land_livestock_and_town_controls(self):
        genome = UnifiedPolicyGenomeV2(**{
            **asdict(BASELINE_UNIFIED_GENOME_V2),
            "target_cows": 2,
            "animal_purchase_start_day": 3,
            "animal_purchase_last_day": 8,
            "target_quadrants": 2,
            "land_purchase_start_day": 3,
            "land_purchase_last_day": 8,
            "cash_to_hire_threshold": 1_500,
            "cash_to_land_threshold": 2_200,
            "livestock_expansion_condition": 1_800,
            "market_hold_condition": 1.1,
            "town_demand_switch_threshold": 7,
            "endgame_horizon": 5,
            "workload_per_hand_limit": 12,
        })
        strategy = compile_strategy(genome)
        capital = strategy.decide(
            state(day=4, money=3_000, quadrants=("NW", "NE"), shops=("YARN_STORE",)),
        )
        policy = capital.policy
        self.assertEqual(capital.name, "capital_setup")
        self.assertEqual(policy.minimum_cash_after_hire, 1_500)
        self.assertEqual(policy.land.minimum_cash_after_purchase, 2_200)
        self.assertTrue(all(plan.minimum_cash_after_purchase >= 1_800 for plan in policy.animals))
        self.assertGreaterEqual(policy.selling.minimum_price_ratio, 1.1)
        self.assertTrue(policy.dynamic_crop_ranking)
        self.assertTrue(policy.workload_based_hiring)
        self.assertEqual(policy.productive_hours_per_unit, 12)
        self.assertEqual(strategy.phase_index(capital), 1)
        self.assertFalse(should_hire(money=1_500, hires_today=0, day=4, hour=0, policy=policy))
        orders = market_actions(
            money=3_000, shed={"MELON": 1}, seeds={}, tiles=[[None]], day=4,
            policy=policy, prices={"MELON": 250}, unlocked_quadrants=("NW",),
        )
        self.assertNotIn(["SELL", "MELON", 1], orders)
        self.assertEqual(strategy.decide(state(day=25, money=9_000)).name, "recovery_and_liquidation")


if __name__ == "__main__":
    unittest.main()
