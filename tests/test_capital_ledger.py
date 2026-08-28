"""Tests for observational capital-flow accounting."""

import unittest

from farm_agent.capital_ledger import daily_peak_rows, daily_rows, snapshot


def observation(day, money, hands=0):
    return {
        "player": 0, "day": day, "hour": 0,
        "farms": [{
            "money": money, "farmer": [0, 0],
            "hands": [[1, 0]] * hands,
            "tiles": [[{"kind": "PLANT", "crop": "WHEAT"}]],
            "unlocked_quadrants": ["NW"],
        }, {"money": 3000, "farmer": [0, 0], "hands": [], "tiles": [[None]]}],
        "private": {"seeds": {"WHEAT": 2}, "shed": {"WHEAT": 3}, "inventories": [{"WHEAT": 1}]},
    }


class CapitalLedgerTests(unittest.TestCase):
    def test_daily_rows_are_observational_and_preserve_capacity(self):
        rows = daily_rows([snapshot(observation(0, 3000)), snapshot(observation(1, 2850, 1))])
        self.assertIsNone(rows[0]["net_cash_change"])
        self.assertEqual(rows[1]["net_cash_change"], -150)
        self.assertEqual(rows[1]["hand_change"], 1)
        self.assertEqual(rows[1]["crop_plots"]["WHEAT"], 1)

    def test_daily_peak_preserves_hands_hired_after_hour_zero(self):
        before = observation(0, 3000, 0)
        after_hire = observation(0, 2990, 4)
        after_hire["hour"] = 1
        rows = daily_peak_rows([snapshot(before), snapshot(after_hire)])
        self.assertEqual(rows[0]["hands"], 0)
        self.assertEqual(rows[0]["peak_hands"], 4)
