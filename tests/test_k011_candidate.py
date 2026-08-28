"""Contract pin for the K011 frozen candidate wrapper."""

import unittest
from unittest.mock import patch

from experiment_agents.k011_day8_conservative_exit import CONFIG, agent


class K011CandidateTests(unittest.TestCase):
    def test_wrapper_uses_day_seven_exit_parameter(self):
        with patch(
            "experiment_agents.k011_day8_conservative_exit.optimization_agent",
            return_value={"farmer": ["PASS"], "hands": [], "market": []},
        ) as optimized:
            action = agent({"player": 0})
        optimized.assert_called_once_with({"player": 0}, config=CONFIG)
        self.assertEqual(action["farmer"], ["PASS"])


if __name__ == "__main__":
    unittest.main()
