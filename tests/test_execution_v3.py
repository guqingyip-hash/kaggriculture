"""Tests for the Execution V3 fixes.

Covers: the audit action/transition pairing (the action returned for the
observation at ``steps[k]`` is recorded on ``steps[k + 1]``), seed-ledger
checks on global PLANT emission, and day-end route feasibility.
"""

import unittest
from dataclasses import replace
from types import SimpleNamespace

from farm_agent.models import CropPlan, FarmPolicy
from farm_agent.planning import assign_unit_actions
from farm_agent.tasks import PersistentTaskQueue
from scripts.trace_action_value import trace_episode


def _obs(day, hour, watered):
    tile = {
        "kind": "PLANT",
        "crop": "WHEAT",
        "planted_day": day,
        "watered_today": watered,
        "yield_units": 0,
        "fertilized_until_day": -1,
    }
    farm = {
        "money": 1000.0,
        "farmer": [0, 0],
        "hands": [],
        "tiles": [[tile]],
        "hires_today": 0,
        "unlocked_quadrants": ["NW"],
    }
    opponent = dict(farm)
    return {
        "player": 0,
        "day": day,
        "hour": hour,
        "farms": [farm, opponent],
        "private": {"shed": {}, "seeds": {}, "inventories": [{}]},
        "market": {"prices": {}, "inventory": {}},
    }


def _step(obs, action):
    return SimpleNamespace(observation=obs, action=action, reward=0.0)


class TracePairingTests(unittest.TestCase):
    def test_action_is_paired_with_the_transition_it_drove(self):
        water = {"farmer": ["WATER"], "hands": [], "market": []}
        steps = [
            (_step(_obs(0, 0, watered=False), None), _step(_obs(0, 0, False), None)),
            (_step(_obs(0, 1, watered=True), water), _step(_obs(0, 1, True), None)),
            (
                _step(
                    _obs(0, 2, watered=True),
                    {"farmer": ["PASS"], "hands": [], "market": []},
                ),
                _step(_obs(0, 2, True), None),
            ),
        ]
        env = SimpleNamespace(steps=steps)
        summary = trace_episode(env, 0)
        counts = summary["category_counts"]
        # The WATER returned for the unwatered observation must be credited
        # to the transition that watered the tile, not the next one.
        self.assertEqual(counts.get("water_confirmed", 0), 1)
        self.assertEqual(counts.get("water_no_effect", 0), 0)
        self.assertEqual(counts.get("pass_unavoidable", 0), 1)


class GlobalPlantSeedLedgerTests(unittest.TestCase):
    def test_global_plant_never_exceeds_seed_stock(self):
        policy = replace(
            FarmPolicy(crops=(CropPlan("WHEAT", 3, 10, 4, 25),)),
            global_task_scheduling=True,
        )
        actions = assign_unit_actions(
            tiles=[[None, None, None]],
            positions=[(0, 0), (1, 0), (2, 0)],
            inventories=[{}, {}, {}],
            seeds={"WHEAT": 1},
            shed={},
            day=2,
            hour=0,
            policy=policy,
            task_queue=PersistentTaskQueue(),
        )
        # The engine atomically rejects every PLANT for a crop when requests
        # exceed seed stock, so emission must stop at the available seed.
        self.assertEqual(actions.count(["PLANT", "WHEAT"]), 1)


class DayEndFeasibilityTests(unittest.TestCase):
    def _queue(self):
        queue = PersistentTaskQueue()
        queue.refresh(
            tiles=[[None, None, None, {
                "kind": "PLANT",
                "crop": "MELON",
                "planted_day": 0,
                "watered_today": True,
                "yield_units": 1,
                "fertilized_until_day": -1,
            }]],
            seeds={},
            day=15,
            hour=0,
            policy=FarmPolicy(crops=(CropPlan("MELON", 1, 80, 12, 17),)),
            prices={"MELON": 250},
        )
        return queue

    def test_unreachable_before_midnight_is_not_assigned(self):
        # HARVEST deadline is tomorrow, but the position resets at day end,
        # so a 3-tile walk starting at hour 22 can never complete today.
        queue = self._queue()
        assigned = queue.assign(
            positions=[(0, 0)],
            current_step=15 * 24 + 22,
            persistent_bonus=40,
            require_feasible=True,
        )
        self.assertEqual(assigned, {})

    def test_reachable_before_midnight_is_assigned(self):
        queue = self._queue()
        assigned = queue.assign(
            positions=[(0, 0)],
            current_step=15 * 24 + 20,
            persistent_bonus=40,
            require_feasible=True,
        )
        self.assertEqual(len(assigned), 1)
        self.assertEqual(assigned[0].kind, "HARVEST")


if __name__ == "__main__":
    unittest.main()
