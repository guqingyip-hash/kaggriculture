"""Ensure the experimental commitment path remains opt-in."""

import unittest
from unittest.mock import patch

from farm_agent.memory import memory_for_player
from farm_agent.optimization import OptimizationConfig, optimization_decision
from farm_agent.strategy import CandidatePlan
from farm_agent.models import ECONOMIC_V5


def observation(day):
    return {
        "player": 0, "step": day * 24, "day": day, "hour": 0,
        "farms": [{"money": 5000, "farmer": [0, 0], "hands": [], "tiles": [[None]], "unlocked_quadrants": ["NW"]}, {"money": 5000, "farmer": [0, 0], "hands": [], "tiles": [[None]], "unlocked_quadrants": ["NW"]}],
        "private": {"seeds": {}, "shed": {}, "inventories": [{}]},
        "market": {"prices": {}, "inventory": {}}, "town": {"unlocked_shops": []},
    }


class OptimizationCommitmentTests(unittest.TestCase):
    def test_positive_commitment_populates_memory_without_changing_controller_contract(self):
        plans = [
            CandidatePlan("baseline_v5", ECONOMIC_V5, 10, 10, 10, ()),
            CandidatePlan("other", ECONOMIC_V5, 20, 20, 20, ()),
        ]
        memory_for_player(0).reset()
        with patch("farm_agent.optimization.generate_candidate_plans", return_value=plans), patch("farm_agent.optimization.act_with_policy", return_value={"farmer": ["PASS"], "hands": [], "market": []}):
            _, selected, _, _ = optimization_decision(
                observation(0),
                config=OptimizationConfig(
                    commitment_days=3,
                    minimum_switch_improvement=1,
                ),
            )
        memory = memory_for_player(0)
        self.assertEqual(selected.name, "other")
        self.assertEqual(memory.strategic_commitment.name, "other")
        self.assertEqual(memory.strategic_commitment.commit_until_day, 3)
