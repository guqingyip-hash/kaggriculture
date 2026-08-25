"""Tests for task-utilization instrumentation and finalists."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from experiment_agents.balanced8_three_hands import (
    BALANCED8_THREE_HANDS_POLICY,
)
from experiment_agents.fast8_two_hands import FAST8_TWO_HANDS_POLICY
from scripts.analyze_utilization import ActionCounter


class UtilizationTests(unittest.TestCase):
    def test_counter_separates_roles_and_action_types(self):
        counter = ActionCounter()
        counter.record({
            "farmer": ["WATER"],
            "hands": [["EAST"], ["PASS"]],
            "market": [["HIRE"], ["SELL", "WHEAT", 2]],
        })
        summary = counter.summary()
        self.assertEqual(summary["roles"]["farmer"]["direct_work_rate"], 1.0)
        self.assertEqual(summary["roles"]["hand_1"]["move_rate"], 1.0)
        self.assertEqual(summary["roles"]["hand_2"]["pass_rate"], 1.0)
        self.assertEqual(summary["market_operations"], {"HIRE": 1, "SELL": 1})

    def test_finalist_policies_match_component_sweep(self):
        self.assertEqual(
            [(crop.crop, crop.target_plots, crop.harvest_age_days)
             for crop in BALANCED8_THREE_HANDS_POLICY.crops],
            [("WHEAT", 4, 3), ("CARROT", 4, 3)],
        )
        self.assertEqual(BALANCED8_THREE_HANDS_POLICY.max_hands_per_day, 3)
        self.assertEqual(
            [(crop.crop, crop.target_plots, crop.harvest_age_days)
             for crop in FAST8_TWO_HANDS_POLICY.crops],
            [("CARROT", 4, 3), ("WHEAT", 4, 2)],
        )
        self.assertEqual(FAST8_TWO_HANDS_POLICY.max_hands_per_day, 2)


if __name__ == "__main__":
    unittest.main()

