"""Tests for persistent tasks and global matching."""

import unittest
from dataclasses import replace

from farm_agent.models import ECONOMIC_V5
from farm_agent.tasks import PersistentTaskQueue, generate_tasks


def plant(crop, *, watered=False, units=1, day=0):
    return {
        "kind": "PLANT",
        "crop": crop,
        "planted_day": day,
        "watered_today": watered,
        "yield_units": units,
        "fertilized_until_day": -1,
    }


class GlobalTaskTests(unittest.TestCase):
    def test_water_is_more_valuable_than_dig(self):
        tiles = [[plant("MELON"), {"kind": "WEED"}]]
        tasks = generate_tasks(
            tiles=tiles, seeds={}, day=2, hour=3,
            policy=ECONOMIC_V5, prices={"MELON": 250},
        )
        water = next(task for task in tasks if task.kind == "WATER")
        dig = next(task for task in tasks if task.kind == "DIG")
        self.assertGreater(water.value, dig.value)

    def test_two_units_receive_distinct_global_targets(self):
        tiles = [[plant("MELON"), plant("TOMATO")]]
        queue = PersistentTaskQueue()
        queue.refresh(
            tiles=tiles, seeds={}, day=2, hour=0,
            policy=ECONOMIC_V5,
            prices={"MELON": 250, "TOMATO": 60},
        )
        assigned = queue.assign(
            positions=[(0, 0), (1, 0)],
            current_step=48,
            persistent_bonus=40,
        )
        self.assertEqual(len(assigned), 2)
        self.assertEqual(len({task.target for task in assigned.values()}), 2)

    def test_assignment_is_retained_while_task_remains_valid(self):
        tiles = [[plant("MELON"), plant("TOMATO")]]
        queue = PersistentTaskQueue()
        queue.refresh(
            tiles=tiles, seeds={}, day=2, hour=0,
            policy=ECONOMIC_V5,
            prices={"MELON": 250, "TOMATO": 60},
        )
        first = queue.assign(
            positions=[(0, 0)], current_step=48, persistent_bonus=100
        )[0]
        queue.refresh(
            tiles=tiles, seeds={}, day=2, hour=1,
            policy=ECONOMIC_V5,
            prices={"MELON": 250, "TOMATO": 60},
        )
        second = queue.assign(
            positions=[(1, 0)], current_step=49, persistent_bonus=100
        )[0]
        self.assertEqual(first.task_id, second.task_id)

    def test_completed_water_task_disappears_on_refresh(self):
        queue = PersistentTaskQueue()
        queue.refresh(
            tiles=[[plant("MELON")]], seeds={}, day=2, hour=0,
            policy=ECONOMIC_V5, prices={"MELON": 250},
        )
        self.assertTrue(queue.tasks)
        queue.refresh(
            tiles=[[plant("MELON", watered=True)]], seeds={}, day=2, hour=1,
            policy=ECONOMIC_V5, prices={"MELON": 250},
        )
        self.assertFalse(any(task.kind == "WATER" for task in queue.tasks.values()))

    def test_global_scheduler_flag_is_opt_in(self):
        self.assertFalse(ECONOMIC_V5.global_task_scheduling)
        self.assertTrue(
            replace(ECONOMIC_V5, global_task_scheduling=True).global_task_scheduling
        )


if __name__ == "__main__":
    unittest.main()
