"""Dependency-free contract test for the current agent."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from main import agent


class AgentContractTests(unittest.TestCase):
    def test_pass_action_matches_controlled_units(self) -> None:
        observation = {
            "player": 0,
            "step": 5,
            "day": 0,
            "hour": 5,
            "farms": [
                {
                    "money": 3000.0,
                    "farmer": [0, 0],
                    "tiles": [[None]],
                    "hands": [[1, 1], [2, 2]],
                },
                {
                    "money": 3000.0,
                    "farmer": [0, 0],
                    "tiles": [[None]],
                    "hands": [],
                },
            ],
            "private": {
                "shed": {"WHEAT": 0},
                "seeds": {"WHEAT": 0},
                "inventories": [{}, {}, {}],
            },
        }

        action = agent(observation)

        self.assertEqual(action["farmer"], ["PASS"])
        self.assertEqual(action["hands"], [["PASS"], ["PASS"]])
        self.assertEqual(action["market"], [])


if __name__ == "__main__":
    unittest.main()
