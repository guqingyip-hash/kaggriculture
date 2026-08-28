"""Tests for strategic holding periods and daily task contracts."""

import unittest
from types import SimpleNamespace

from farm_agent.models import ECONOMIC_V5
from farm_agent.plan_contract import PlanCommitment, choose_committed_plan, compile_daily_task_budget
from farm_agent.state import AgentState


class PlanContractTests(unittest.TestCase):
    def test_commitment_blocks_short_term_switch(self):
        active = PlanCommitment("A", activated_day=2, commit_until_day=5, initial_score=10)
        plans = [SimpleNamespace(name="A", total_score=10), SimpleNamespace(name="B", total_score=100)]
        selected, returned, switched = choose_committed_plan(
            day=3, ranked_plans=plans, active=active,
            commitment_days=3, minimum_improvement=1,
        )
        self.assertEqual(selected.name, "A")
        self.assertEqual(returned, active)
        self.assertFalse(switched)

    def test_commitment_switches_after_horizon_and_margin(self):
        active = PlanCommitment("A", activated_day=2, commit_until_day=5, initial_score=10)
        plans = [SimpleNamespace(name="A", total_score=10), SimpleNamespace(name="B", total_score=12)]
        selected, returned, switched = choose_committed_plan(
            day=5, ranked_plans=plans, active=active,
            commitment_days=2, minimum_improvement=1,
        )
        self.assertEqual(selected.name, "B")
        self.assertEqual(returned.commit_until_day, 7)
        self.assertTrue(switched)

    def test_daily_budget_counts_visible_unwatered_work(self):
        state = AgentState(
            player=0,
            tiles=[[{"kind": "PLANT", "crop": "MELON", "planted_day": 0, "watered_today": False, "yield_units": 1}]],
            positions=[(0, 0)], inventories=[{}], seeds={}, shed={}, money=3000,
            hires_today=0, day=3, hour=0, market_prices={"MELON": 250},
            market_inventory={}, unlocked_shops=(), unlocked_quadrants=("NW",),
        )
        budget = compile_daily_task_budget(state, ECONOMIC_V5)
        self.assertEqual(budget.by_kind["WATER"], 1)
        self.assertEqual(budget.total_tasks, 1)
