"""Tests for opponent-aware strategy selection and hysteresis."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.adaptive import STRATEGIES, desired_strategy, select_strategy
from farm_agent.memory import EpisodeMemory, OpponentSnapshot
from farm_agent.state import AgentState


def state(*, day=5, money=3000):
    return AgentState(
        player=0, tiles=[[None]], positions=[(0, 0)], inventories=[{}],
        seeds={}, shed={}, money=money, hires_today=0, day=day, hour=0,
        market_prices={}, market_inventory={}, unlocked_shops=(),
    )


def opponent(*, money=3000, wheat=0, carrot=0):
    return OpponentSnapshot(
        money=money, hands=0, unlocked_land=1,
        crops={"WHEAT": wheat, "CARROT": carrot},
        structures={}, animals={},
    )


class AdaptiveStrategyTests(unittest.TestCase):
    def test_profile_library_has_distinct_counter_policies(self):
        self.assertEqual(
            [plan.target_plots for plan in STRATEGIES["WHEAT_COUNTER"].crops],
            [6, 2],
        )
        self.assertEqual(
            [plan.target_plots for plan in STRATEGIES["CARROT_COUNTER"].crops],
            [2, 6],
        )

    def test_carrot_heavy_opponent_requests_wheat_counter(self):
        memory = EpisodeMemory(opponent_snapshot=opponent(wheat=1, carrot=4))
        desired, reason = desired_strategy(state(), memory)
        self.assertEqual(desired, "WHEAT_COUNTER")
        self.assertEqual(reason, "opponent_carrot_pressure")

    def test_money_deficit_has_priority_over_crop_counter(self):
        memory = EpisodeMemory(
            opponent_snapshot=opponent(money=5000, wheat=1, carrot=5)
        )
        desired, _ = desired_strategy(state(day=8, money=3000), memory)
        self.assertEqual(desired, "RECOVERY")

    def test_normal_switch_requires_three_confirmations(self):
        memory = EpisodeMemory(opponent_snapshot=opponent(wheat=1, carrot=4))
        self.assertEqual(select_strategy(state(), memory).selected, "EXTENDED")
        self.assertEqual(select_strategy(state(), memory).selected, "EXTENDED")
        self.assertEqual(
            select_strategy(state(), memory).selected, "WHEAT_COUNTER"
        )
        self.assertEqual(memory.strategy_switches, 1)

    def test_endgame_switch_is_immediate(self):
        memory = EpisodeMemory(opponent_snapshot=opponent())
        decision = select_strategy(state(day=27), memory)
        self.assertEqual(decision.selected, "ENDGAME")

    def test_signal_reversal_clears_pending_switch(self):
        memory = EpisodeMemory(opponent_snapshot=opponent(wheat=1, carrot=4))
        select_strategy(state(), memory)
        memory.opponent_snapshot = opponent(wheat=2, carrot=2)
        decision = select_strategy(state(), memory)
        self.assertEqual(decision.selected, "EXTENDED")
        self.assertIsNone(memory.pending_strategy)


if __name__ == "__main__":
    unittest.main()
