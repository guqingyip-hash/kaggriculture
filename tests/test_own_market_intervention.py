"""Pure safety tests for the E4 own-market counterfactual overlay."""

import unittest

from farm_agent.counterfactual import apply_market_intervention


def observation(*, melons: int):
    return {
        "player": 0,
        "farms": [{"farmer": [0, 0], "hands": [], "tiles": [[None]]}],
        "private": {"shed": {"MELON": melons}},
    }


class OwnMarketInterventionTests(unittest.TestCase):
    def test_sell_all_replaces_only_the_target_crop_sale(self):
        action = {
            "farmer": ["PASS"], "hands": [],
            "market": [["SELL", "MELON", 1], ["SELL", "TOMATO", 2]],
        }
        result = apply_market_intervention(
            action, observation(melons=7), crop="MELON", mode="sell_all"
        )
        self.assertEqual(
            result["market"], [["SELL", "TOMATO", 2], ["SELL", "MELON", 7]]
        )

    def test_hold_removes_target_sale_but_preserves_other_orders(self):
        action = {
            "farmer": ["PASS"], "hands": [],
            "market": [["SELL", "MELON", 3], ["SELL", "TOMATO", 2]],
        }
        result = apply_market_intervention(
            action, observation(melons=7), crop="MELON", mode="hold"
        )
        self.assertEqual(result["market"], [["SELL", "TOMATO", 2]])

    def test_sell_all_does_not_create_an_empty_sell_order(self):
        result = apply_market_intervention(
            {"farmer": ["PASS"], "hands": [], "market": []},
            observation(melons=0), crop="MELON", mode="sell_all"
        )
        self.assertEqual(result["market"], [])


if __name__ == "__main__":
    unittest.main()
