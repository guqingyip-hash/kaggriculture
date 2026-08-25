"""Tests for environment-confirmed action auditing."""

import unittest

from farm_agent.effect_audit import TransitionAuditor


def observation(*, position=(0, 0), tile=None, inventory=None, money=100):
    return {
        "player": 0,
        "day": 0,
        "hour": 0,
        "farms": [
            {
                "money": money, "farmer": list(position), "hands": [],
                "tiles": [[tile]], "hires_today": 0,
                "unlocked_quadrants": ["NW"],
            },
            {
                "money": 100, "farmer": [0, 0], "hands": [],
                "tiles": [[None]], "unlocked_quadrants": ["NW"],
            },
        ],
        "private": {
            "shed": {}, "seeds": {},
            "inventories": [inventory or {}],
        },
        "market": {"inventory": {}, "prices": {}},
    }


class EffectAuditTests(unittest.TestCase):
    def test_confirmed_water_counts_but_noop_water_does_not(self):
        before = observation(tile={
            "kind": "PLANT", "crop": "WHEAT", "watered_today": False
        })
        after = observation(tile={
            "kind": "PLANT", "crop": "WHEAT", "watered_today": True
        })
        auditor = TransitionAuditor()
        auditor.observe(before)
        auditor.submit({"farmer": ["WATER"], "hands": [], "market": []})
        auditor.observe(after)
        summary = auditor.summary()
        self.assertEqual(summary["direct_work_requested"], 1)
        self.assertEqual(summary["direct_work_confirmed"], 1)

        auditor.submit({"farmer": ["WATER"], "hands": [], "market": []})
        auditor.observe(after)
        self.assertEqual(auditor.summary()["direct_work_confirmed"], 1)

    def test_confirmed_move_requires_position_change(self):
        before = observation(position=(0, 0))
        after = observation(position=(1, 0))
        after["farms"][0]["tiles"] = [[None, None]]
        auditor = TransitionAuditor()
        auditor.observe(before)
        auditor.submit({"farmer": ["EAST"], "hands": [], "market": []})
        auditor.observe(after)
        self.assertEqual(auditor.summary()["confirmed"]["EAST"], 1)

    def test_market_batch_uses_real_state_change(self):
        auditor = TransitionAuditor()
        auditor.observe(observation(money=100))
        auditor.submit({
            "farmer": ["PASS"], "hands": [],
            "market": [["BUY_SEED", "WHEAT", 1]],
        })
        changed = observation(money=90)
        changed["private"]["seeds"] = {"WHEAT": 1}
        auditor.observe(changed)
        self.assertEqual(auditor.summary()["confirmed"]["MARKET_BATCH"], 1)


if __name__ == "__main__":
    unittest.main()
