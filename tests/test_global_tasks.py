"""Tests for persistent tasks and global matching."""

import unittest
from dataclasses import replace

from farm_agent.models import ECONOMIC_V5, ExecutionOptions
from farm_agent.planning import assign_unit_actions
from farm_agent.tasks import (
    SEASON_LAST_STEP,
    PersistentTaskQueue,
    generate_tasks,
)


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

    def test_eligible_units_limit_global_task_claims(self):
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
            eligible_units={1},
        )
        self.assertEqual(set(assigned), {1})

    def test_endgame_transport_priority_drops_before_global_field_work(self):
        policy = replace(
            ECONOMIC_V5,
            global_task_scheduling=True,
            execution=ExecutionOptions(transport_priority_from_day=28),
        )
        tiles = [[None for _ in range(5)] for _ in range(5)]
        tiles[1][1] = plant("MELON")
        actions = assign_unit_actions(
            tiles=tiles,
            positions=[(1, 1)],
            inventories=[{"MELON": 1}],
            seeds={},
            shed={},
            day=28,
            hour=0,
            policy=policy,
            prices={"MELON": 250},
            task_queue=PersistentTaskQueue(),
        )
        self.assertEqual(actions, [["DROP"]])

    def test_transport_priority_does_not_change_pre_endgame_field_work(self):
        policy = replace(
            ECONOMIC_V5,
            global_task_scheduling=True,
            execution=ExecutionOptions(transport_priority_from_day=28),
        )
        tiles = [[None for _ in range(5)] for _ in range(5)]
        tiles[1][1] = plant("MELON")
        actions = assign_unit_actions(
            tiles=tiles,
            positions=[(1, 1)],
            inventories=[{"MELON": 1}],
            seeds={},
            shed={},
            day=27,
            hour=0,
            policy=policy,
            prices={"MELON": 250},
            task_queue=PersistentTaskQueue(),
        )
        self.assertEqual(actions, [["WATER"]])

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

    def test_final_day_harvest_deadline_is_the_real_season_end(self):
        tasks = generate_tasks(
            tiles=[[plant("MELON", watered=True, day=0)]],
            seeds={},
            day=29,
            hour=0,
            policy=ECONOMIC_V5,
            prices={"MELON": 250},
        )
        harvest = next(task for task in tasks if task.kind == "HARVEST")
        self.assertEqual(harvest.deadline_step, SEASON_LAST_STEP)

    def test_non_terminal_harvest_can_keep_its_next_day_deadline(self):
        tasks = generate_tasks(
            tiles=[[plant("MELON", watered=True, day=0)]],
            seeds={},
            day=15,
            hour=0,
            policy=ECONOMIC_V5,
            prices={"MELON": 250},
        )
        harvest = next(task for task in tasks if task.kind == "HARVEST")
        self.assertEqual(harvest.deadline_step, 15 * 24 + 23 + 24)

    def test_global_scheduler_flag_is_opt_in(self):
        self.assertFalse(ECONOMIC_V5.global_task_scheduling)
        self.assertTrue(
            replace(ECONOMIC_V5, global_task_scheduling=True).global_task_scheduling
        )


if __name__ == "__main__":
    unittest.main()
