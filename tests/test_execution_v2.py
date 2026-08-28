"""Focused contracts for the isolated Execution V2 behavior."""

import unittest
from dataclasses import replace

from farm_agent.models import ECONOMIC_V5, EXECUTION_V2, TRANSPORT_ONLY_EXECUTION
from farm_agent.planning import assign_unit_actions
from farm_agent.tasks import PersistentTaskQueue


def plant(crop="MELON", watered=False):
    return {
        "kind": "PLANT",
        "crop": crop,
        "planted_day": 0,
        "watered_today": watered,
        "yield_units": 1,
        "fertilized_until_day": -1,
    }


class ExecutionV2Tests(unittest.TestCase):
    def test_deadline_step_is_still_actionable(self):
        queue = PersistentTaskQueue()
        queue.refresh(
            tiles=[[plant()]], seeds={}, day=0, hour=0,
            policy=ECONOMIC_V5, prices={"MELON": 250},
        )
        assigned = queue.assign(
            positions=[(0, 0)], current_step=23, persistent_bonus=0,
            require_feasible=True,
        )
        self.assertEqual(set(assigned), {0})

    def test_impossible_route_is_not_assigned(self):
        queue = PersistentTaskQueue()
        queue.refresh(
            tiles=[[None, None, plant()]], seeds={}, day=0, hour=0,
            policy=ECONOMIC_V5, prices={"MELON": 250},
        )
        assigned = queue.assign(
            positions=[(0, 0)], current_step=23, persistent_bonus=0,
            require_feasible=True,
        )
        self.assertEqual(assigned, {})

    def test_v2_does_not_assign_carrying_unit_a_field_task(self):
        policy = replace(ECONOMIC_V5, execution=EXECUTION_V2)
        actions = assign_unit_actions(
            tiles=[[plant(), None]],
            positions=[(1, 0)],
            inventories=[{"MELON": 1}],
            seeds={}, shed={}, day=2, hour=0,
            policy=policy, prices={"MELON": 250},
            task_queue=PersistentTaskQueue(),
        )
        self.assertEqual(actions, [["WEST"]])

    def test_transport_switch_can_be_enabled_independently(self):
        actions = assign_unit_actions(
            tiles=[[plant(), None]],
            positions=[(1, 0)],
            inventories=[{"MELON": 1}],
            seeds={}, shed={}, day=2, hour=0,
            policy=ECONOMIC_V5, prices={"MELON": 250},
            task_queue=PersistentTaskQueue(),
            execution=TRANSPORT_ONLY_EXECUTION,
        )
        self.assertEqual(actions, [["WEST"]])


if __name__ == "__main__":
    unittest.main()
