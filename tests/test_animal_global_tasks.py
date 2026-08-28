"""Regression tests for Kimi livestock tasks in the global queue."""

import unittest

from farm_agent.models import AnimalPlan, FarmPolicy
from farm_agent.tasks import PersistentTaskQueue, generate_tasks


POLICY = FarmPolicy(
    crops=(),
    animals=(AnimalPlan("COW", "PASTURE", 1, care=True, collect_fertilizer=True, buy_feed=True),),
    global_task_scheduling=True,
)


class AnimalGlobalTaskTests(unittest.TestCase):
    def test_animal_state_creates_service_tasks(self):
        tiles = [[{
            "kind": "PASTURE", "animal": "COW", "fed_today": True,
            "cared_today": False, "fertilizer_available": True,
            "yield_units": 2,
        }]]
        tasks = generate_tasks(
            tiles=tiles, seeds={}, day=8, hour=3, policy=POLICY,
            prices={"MILK": 160},
        )
        self.assertEqual(
            {task.kind for task in tasks},
            {"ANIMAL_HARVEST", "COLLECT_FERTILIZER", "CARE"},
        )

    def test_feed_only_assigns_to_worker_carrying_wheat(self):
        tiles = [[{
            "kind": "PASTURE", "animal": "COW", "fed_today": False,
            "cared_today": False, "fertilizer_available": False,
            "yield_units": 0,
        }]]
        queue = PersistentTaskQueue()
        queue.refresh(
            tiles=tiles, seeds={}, day=8, hour=3, policy=POLICY,
            prices={"MILK": 160},
        )
        assignments = queue.assign(
            positions=[(0, 0), (0, 0)], current_step=8 * 24 + 3,
            persistent_bonus=0.0,
            inventories=[{}, {"WHEAT": 1}],
        )
        self.assertEqual(set(assignments), {1})
        self.assertEqual(assignments[1].kind, "FEED")

    def test_empty_workers_do_not_receive_feed_task(self):
        tiles = [[{
            "kind": "PASTURE", "animal": "COW", "fed_today": False,
            "yield_units": 0,
        }]]
        queue = PersistentTaskQueue()
        queue.refresh(
            tiles=tiles, seeds={}, day=8, hour=3, policy=POLICY,
            prices={"MILK": 160},
        )
        assignments = queue.assign(
            positions=[(0, 0)], current_step=8 * 24 + 3,
            persistent_bonus=0.0, inventories=[{}],
        )
        self.assertEqual(assignments, {})
