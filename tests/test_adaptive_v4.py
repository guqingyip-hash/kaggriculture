"""Contract tests for public opponent-pressure detection."""

import unittest

from experiment_agents.adaptive_v4 import pressured_by_rival


def observation(opponent_tiles):
    return {
        "player": 0,
        "farms": [
            {"money": 3000, "farmer": [4, 4], "hands": [], "tiles": [[None]]},
            {"money": 3000, "farmer": [4, 4], "hands": [], "tiles": [opponent_tiles]},
        ],
    }


class AdaptiveV4Tests(unittest.TestCase):
    def test_melon_supply_triggers_pressure(self):
        melons = [
            {"kind": "PLANT", "crop": "MELON"} for _ in range(8)
        ]
        self.assertTrue(pressured_by_rival(observation(melons)))

    def test_empty_rival_keeps_high_return_default(self):
        self.assertFalse(pressured_by_rival(observation([None] * 10)))


if __name__ == "__main__":
    unittest.main()
