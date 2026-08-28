"""Unit-level PASS opportunity classifications."""

import unittest

from farm_agent.pass_audit import assess_pass


def observation(*, hour=0, tile=None):
    return {
        "player": 0,
        "hour": hour,
        "farms": [{"tiles": [[tile]]}, {"tiles": [[None]]}],
    }


class PassAuditTests(unittest.TestCase):
    def test_reachable_unwatered_crop_is_not_idle_waiting(self):
        result = assess_pass(
            observation(tile={"kind": "PLANT", "watered_today": False}),
            unit=0, position=(0, 0), inventory={},
        )
        self.assertEqual(result.category, "pass_reachable_work")

    def test_carried_item_is_reported_as_transport_pending(self):
        result = assess_pass(observation(), unit=0, position=(0, 0), inventory={"WHEAT": 1})
        self.assertEqual(result.category, "pass_transport_pending")

    def test_late_unreachable_work_is_not_counted_as_reachable(self):
        obs = {
            "player": 0, "hour": 23,
            "farms": [{"tiles": [[None, {"kind": "WEED"}]]}, {"tiles": [[None]]}],
        }
        result = assess_pass(obs, unit=0, position=(0, 0), inventory={})
        self.assertEqual(result.category, "pass_work_not_reachable_today")
