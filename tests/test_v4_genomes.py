"""Contracts for the V4 bounded macro program and stateful execution genome."""

from dataclasses import asdict, replace
import random
import unittest

from farm_agent.execution_genome import ExecutionGenomeV3
from farm_agent.execution_genome_v4 import (
    BASELINE_EXECUTION_GENOME_V4, ExecutionGenomeV4, execution_genome_v4_from_dict,
    migrate_v3_execution_to_v4, repair_execution_genome_v4, role_assignments,
)
from farm_agent.macro_genome_v4 import (
    BASELINE_MACRO_GENOME_V4, MacroGenomeV4, PredicateGene, RuleGene,
    evaluate_rule, macro_genome_v4_from_dict, migrate_v2_to_v4,
    random_macro_genome_v4,
)
from farm_agent.state import AgentState
from farm_agent.strategy_compiler_v4 import StrategyMemoryV4, compile_strategy_v4
from farm_agent.unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2
from farm_agent.economics import market_actions


def state(day: int, hour: int = 0, money: float = 3000) -> AgentState:
    return AgentState(
        player=0, tiles=[[None]], positions=[(0, 0)], inventories=[{}],
        seeds={}, shed={}, money=money, hires_today=0, day=day, hour=hour,
        market_prices={}, market_inventory={}, unlocked_shops=(),
    )


class MacroGenomeV4Tests(unittest.TestCase):
    def test_round_trip_and_fixed_shape(self):
        genome = random_macro_genome_v4(random.Random(4))
        restored = macro_genome_v4_from_dict(asdict(genome))
        self.assertEqual(restored, genome)
        self.assertEqual(len(restored.routes), 4)
        self.assertTrue(all(len(route.stages) == 5 for route in restored.routes))

    def test_v2_migration_is_single_route_and_gate_off(self):
        genome = migrate_v2_to_v4(BASELINE_UNIFIED_GENOME_V2)
        self.assertEqual(genome.active_route_count, 1)
        self.assertFalse(genome.route_gate.enabled)
        self.assertEqual(genome.routes[0].stages[-1].maximum_day, 29)

    def test_rule_supports_keyed_feature_and_missing_defaults(self):
        rule = RuleGene(True, PredicateGene("crop_count", "MELON", ">=", 4))
        self.assertTrue(evaluate_rule(rule, {"crop_count": {"MELON": 5}}))
        self.assertFalse(evaluate_rule(rule, {}))

    def test_stage_is_monotone_and_respects_commitment(self):
        genome = BASELINE_MACRO_GENOME_V4
        first = genome.routes[0].stages[0]
        first = replace(first, maximum_day=0, minimum_commitment_hours=48)
        route = replace(genome.routes[0], stages=(first, *genome.routes[0].stages[1:]))
        strategy = compile_strategy_v4(replace(genome, routes=(route, *genome.routes[1:])))
        memory = StrategyMemoryV4()
        self.assertEqual(strategy.decide(state(1), memory).stage_index, 0)
        self.assertGreaterEqual(strategy.decide(state(3), memory).stage_index, 1)
        old = memory.active_stage_index
        strategy.decide(state(3, 1, 1), memory)
        self.assertGreaterEqual(memory.active_stage_index, old)

    def test_compiled_contract_exposes_targets_and_task_permissions(self):
        strategy = compile_strategy_v4(BASELINE_MACRO_GENOME_V4)
        self.assertEqual(len(strategy.routes), 4)
        self.assertIn("PLANT", strategy.routes[0][0].allowed_task_kinds)
        self.assertIn("BUILD_STRUCTURE", strategy.routes[0][0].forbidden_task_kinds)
        self.assertIn("crops", strategy.routes[0][0].targets)


class ExecutionGenomeV4Tests(unittest.TestCase):
    def test_role_ratios_repair_and_allocate_every_unit(self):
        genome = repair_execution_genome_v4(replace(
            BASELINE_EXECUTION_GENOME_V4,
            worker_role_ratios=(2.0, 1.0, 1.0, 0.0, 0.0),
        ))
        self.assertAlmostEqual(sum(genome.worker_role_ratios), 1.0)
        self.assertEqual(len(role_assignments(genome, 13)), 13)

    def test_v3_migration_and_v4_round_trip(self):
        genome = migrate_v3_execution_to_v4(ExecutionGenomeV3(worker_role_mode="logistics_reserve"))
        self.assertEqual(execution_genome_v4_from_dict(asdict(genome)), genome)
        self.assertGreater(genome.worker_role_ratios[2], 0)

    def test_invalid_vector_width_is_rejected(self):
        with self.assertRaises(ValueError):
            repair_execution_genome_v4(ExecutionGenomeV4(chain_priority=(1.0,)))


class RuntimeMappingV4Tests(unittest.TestCase):
    def test_total_hiring_target_changes_market_actions(self):
        policy = compile_strategy_v4(BASELINE_MACRO_GENOME_V4).routes[0][0].policy
        at_target = market_actions(
            money=5000, shed={}, seeds={}, tiles=[[None]], day=0, hour=0,
            policy=replace(policy, target_hands=2, max_hands_per_day=8), current_hand_count=2,
        )
        below_target = market_actions(
            money=5000, shed={}, seeds={}, tiles=[[None]], day=0, hour=0,
            policy=replace(policy, target_hands=2, max_hands_per_day=8), current_hand_count=0,
        )
        self.assertNotIn(["HIRE"], at_target)
        self.assertIn(["HIRE"], below_target)

    def test_land_purchase_budget_is_a_real_gate(self):
        policy = compile_strategy_v4(BASELINE_MACRO_GENOME_V4).routes[0][1].policy
        blocked = market_actions(
            money=10_000, shed={}, seeds={}, tiles=[[None]], day=3, hour=0,
            policy=replace(policy, land=replace(policy.land, target_quadrants=2, maximum_purchase_budget=999)),
        )
        allowed = market_actions(
            money=10_000, shed={}, seeds={}, tiles=[[None]], day=3, hour=0,
            policy=replace(policy, land=replace(policy.land, target_quadrants=2, maximum_purchase_budget=1000)),
        )
        self.assertNotIn(["BUY_LAND"], blocked)
        self.assertIn(["BUY_LAND"], allowed)


if __name__ == "__main__":
    unittest.main()
