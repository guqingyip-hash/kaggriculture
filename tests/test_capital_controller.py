"""Unit tests for the staged-capital candidate's irreversible cash gates."""

import unittest

from farm_agent.capital_controller import CapitalPhase, decide_capital_phase
from farm_agent.economics import MAX_MARKET_ORDERS, market_actions
from farm_agent.memory import EpisodeMemory
from farm_agent.state import AgentState


def state(*, day: int, money: float, quadrants: int = 1) -> AgentState:
    names = ("NW", "NE", "SW", "SE")[:quadrants]
    tiles = [[None for _ in range(5)] for _ in range(5)]
    return AgentState.from_observation({
        "player": 0,
        "day": day,
        "hour": 0,
        "farms": [
            {
                "money": money,
                "farmer": [4, 4],
                "hands": [],
                "tiles": tiles,
                "hires_today": 0,
                "unlocked_quadrants": list(names),
            },
            {"money": 3000, "farmer": [4, 4], "hands": [], "tiles": tiles},
        ],
        "private": {"shed": {}, "seeds": {}, "inventories": [{}]},
    })


class CapitalControllerTests(unittest.TestCase):
    def test_opening_is_small_and_cash_safe(self):
        decision = decide_capital_phase(state(day=0, money=3000), EpisodeMemory())
        self.assertEqual(decision.phase, CapitalPhase.BOOTSTRAP)
        self.assertEqual(decision.policy.land.target_quadrants, 1)
        self.assertEqual(decision.policy.max_hands_per_day, 4)
        self.assertFalse(any(plan.target_count for plan in decision.policy.animals))

    def test_first_payout_blocks_land_and_animals(self):
        decision = decide_capital_phase(state(day=4, money=2800), EpisodeMemory())
        self.assertEqual(decision.phase, CapitalPhase.FIRST_PAYOUT)
        self.assertEqual(decision.policy.land.target_quadrants, 1)
        self.assertFalse(any(plan.target_count for plan in decision.policy.animals))

    def test_expansion_requires_day_and_cash_gate(self):
        early = decide_capital_phase(state(day=7, money=10000), EpisodeMemory())
        late = decide_capital_phase(state(day=9, money=6000), EpisodeMemory())
        self.assertNotEqual(early.phase, CapitalPhase.EXPAND)
        self.assertEqual(late.phase, CapitalPhase.EXPAND)
        self.assertEqual(late.policy.land.target_quadrants, 2)

    def test_compound_requires_existing_land_and_cash(self):
        not_ready = decide_capital_phase(state(day=14, money=12000), EpisodeMemory())
        ready = decide_capital_phase(state(day=14, money=10000, quadrants=2), EpisodeMemory())
        self.assertNotEqual(not_ready.phase, CapitalPhase.COMPOUND)
        self.assertEqual(ready.phase, CapitalPhase.COMPOUND)
        self.assertFalse(any(plan.target_count for plan in ready.policy.animals))

    def test_endgame_is_always_liquidation(self):
        decision = decide_capital_phase(state(day=27, money=500), EpisodeMemory())
        self.assertEqual(decision.phase, CapitalPhase.LIQUIDATE)
        self.assertEqual(decision.policy.last_hiring_day, 26)

    def test_adaptation_phase_is_reachable_after_compound(self):
        decision = decide_capital_phase(state(day=18, money=12000, quadrants=3), EpisodeMemory())
        self.assertEqual(decision.phase, CapitalPhase.ADAPT)

    def test_bootstrap_orders_keep_hires_and_seed_purchase(self):
        policy = decide_capital_phase(state(day=0, money=3000), EpisodeMemory()).policy
        orders = market_actions(
            money=3000,
            shed={},
            seeds={},
            tiles=[[None for _ in range(5)] for _ in range(5)],
            day=0,
            hour=0,
            hires_today=0,
            policy=policy,
        )
        self.assertLessEqual(len(orders), MAX_MARKET_ORDERS)
        self.assertTrue(any(order[0] == "HIRE" for order in orders))
        self.assertTrue(any(order[:2] == ["BUY_SEED", "WHEAT"] for order in orders))
        self.assertTrue(any(order[:2] == ["BUY_SEED", "CARROT"] for order in orders))
        self.assertFalse(any(order[0] == "BUY_LAND" for order in orders))

    def test_daily_delta_uses_observed_previous_day_cash(self):
        memory = EpisodeMemory(daily_money={4: 2500.0})
        decision = decide_capital_phase(state(day=5, money=2800), memory)
        self.assertEqual(decision.observed_daily_cash_delta, 300.0)
