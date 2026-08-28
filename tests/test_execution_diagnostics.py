"""Regression checks for policy-aware PASS explanations."""

import unittest

from farm_agent.execution_diagnostics import assess_policy_pass
from farm_agent.models import AnimalPlan, CropPlan, FarmPolicy


def observation(*, tiles, positions=((0, 0),), inventories=(), hour=0):
    farmer, *hands = positions
    return {
        "player": 0,
        "day": 0,
        "hour": hour,
        "farms": [{
            "money": 3000, "farmer": list(farmer), "hands": [list(p) for p in hands],
            "tiles": tiles, "unlocked_quadrants": ["NW"],
        }, {"money": 3000, "farmer": [0, 0], "hands": [], "tiles": [[None]]}],
        "private": {"seeds": {}, "shed": {}, "inventories": list(inventories)},
        "market": {"prices": {"WHEAT": 10, "EGG": 30}, "inventory": {}},
    }


class ExecutionDiagnosticsTests(unittest.TestCase):
    def test_visible_crop_can_be_excluded_by_selected_portfolio(self):
        obs = observation(tiles=[[{"kind": "PLANT", "crop": "CARROT", "watered_today": False}]])
        policy = FarmPolicy((CropPlan("WHEAT", 1, 10, 4, 20),))
        result = assess_policy_pass(obs, policy=policy, unit=0, position=(0, 0), inventory={})
        self.assertEqual(result.category, "policy_excluded_visible_work")
        self.assertEqual(result.visible_work_kinds, ("WATER:CARROT",))

    def test_feed_is_resource_blocked_without_carried_wheat(self):
        obs = observation(tiles=[[{"kind": "PASTURE", "animal": "COW", "fed_today": False}]])
        policy = FarmPolicy((), animals=(AnimalPlan("COW", "PASTURE", 1, 8),))
        result = assess_policy_pass(obs, policy=policy, unit=0, position=(0, 0), inventory={})
        self.assertEqual(result.category, "resource_blocked")

    def test_visible_task_claimed_by_nearer_worker_is_not_an_allocator_gap(self):
        obs = observation(
            tiles=[[None, {"kind": "PLANT", "crop": "WHEAT", "watered_today": False}]],
            positions=((0, 0), (4, 0)), inventories=({}, {}),
        )
        policy = FarmPolicy((CropPlan("WHEAT", 1, 10, 4, 20),))
        result = assess_policy_pass(obs, policy=policy, unit=1, position=(4, 0), inventory={})
        self.assertEqual(result.category, "claimed_by_other_unit")

    def test_carried_item_remains_a_transport_case(self):
        obs = observation(tiles=[[None]])
        result = assess_policy_pass(obs, policy=FarmPolicy(()), unit=0, position=(0, 0), inventory={"WHEAT": 1})
        self.assertEqual(result.category, "transport_pending")

    def test_exclusion_exposes_harvest_kind_for_followup_ablation(self):
        obs = observation(tiles=[[{
            "kind": "PLANT", "crop": "MELON", "watered_today": True,
            "yield_units": 2,
        }]])
        policy = FarmPolicy((CropPlan("WHEAT", 1, 10, 4, 20),))
        result = assess_policy_pass(obs, policy=policy, unit=0, position=(0, 0), inventory={})
        self.assertIn("HARVEST:MELON", result.visible_work_kinds)

    def test_partial_yield_before_policy_harvest_day_is_not_excluded_work(self):
        obs = observation(tiles=[[{
            "kind": "PLANT", "crop": "MELON", "planted_day": 0,
            "watered_today": True, "yield_units": 1,
        }]])
        obs["day"] = 10
        policy = FarmPolicy((CropPlan("MELON", 1, 80, 12, 17),))
        result = assess_policy_pass(obs, policy=policy, unit=0, position=(0, 0), inventory={})
        self.assertEqual(result.category, "deferred_harvest_by_policy")
