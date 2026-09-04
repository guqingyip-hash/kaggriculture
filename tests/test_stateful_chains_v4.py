"""Behaviour tests proving V4 chain metadata changes real scheduling."""

from dataclasses import replace
import unittest

from farm_agent.execution_genome_v4 import BASELINE_EXECUTION_GENOME_V4, CHAIN_NAMES
from farm_agent.stateful_chains_v4 import StatefulExecutionProfileV4, StatefulChainMemory, ChainInstance
from farm_agent.tasks import PersistentTaskQueue, Task, generate_tasks
from farm_agent.models import AnimalPlan, CropPlan, FarmPolicy


class DummyMemory:
    def __init__(self):
        self.task_queue = PersistentTaskQueue()
        self.v4_execution_memory = None
        self.v4_allowed_task_kinds = ()
        self.execution_trace = None
        self.compiled_stage_name = "test"


class StatefulChainV4Tests(unittest.TestCase):
    def test_generated_tasks_have_semantic_chain_metadata(self):
        tasks = generate_tasks(
            tiles=[[{"kind": "PLANT", "crop": "WHEAT", "planted_day": 0, "watered_today": False}]],
            seeds={}, day=0, hour=0,
            policy=FarmPolicy((CropPlan("WHEAT", 1, 10, 4, 20),)), prices={"WHEAT": 10},
        )
        self.assertEqual(tasks[0].chain_id, "CROP_CYCLE")
        self.assertEqual(tasks[0].chain_step, 2)

    def test_chain_preference_can_retain_semantic_chain_across_task_ids(self):
        queue = PersistentTaskQueue(tasks={
            "crop": Task("crop", "WATER", (0, 1), 20, 70, ("WATER",), chain_id="CROP_CYCLE", chain_step=2),
            "animal": Task("animal", "FEED", (1, 0), 20, 100, ("FEED",), chain_id="LIVESTOCK_DAILY", chain_step=1),
        })
        selected = queue.assign(
            positions=[(0, 0)], current_step=2, persistent_bonus=0,
            unit_chain_preferences={0: "CROP_CYCLE"}, interrupt_margin=50,
        )
        self.assertEqual(selected[0].chain_id, "CROP_CYCLE")

    def test_stalled_chain_is_released(self):
        genome = replace(BASELINE_EXECUTION_GENOME_V4, stall_timeout=2, chain_failure_policy="release")
        profile = StatefulExecutionProfileV4(genome)
        memory = StatefulChainMemory({0: ChainInstance("CROP_CYCLE", 0, 0, 0)})
        class S: day=0; hour=3
        self.assertEqual(profile._preferences(S(), memory), {})
        self.assertEqual(memory.instances, {})

    def test_feed_batch_gene_changes_generated_action(self):
        policy = FarmPolicy((), animals=(AnimalPlan("COW", "PASTURE", 2, buy_feed=True),))
        tiles = [[{"kind": "PASTURE", "animal": "COW", "fed_today": False} for _ in range(2)]]
        tasks = generate_tasks(
            tiles=tiles, seeds={}, day=1, hour=0, policy=policy, prices={},
            positions=[(0, 0)], inventories=[{}], shed={"WHEAT": 10},
            batch_limits={"feed_batch_size": 1},
        )
        pickup = next(task for task in tasks if task.kind == "PICKUP_FEED")
        self.assertEqual(pickup.action[-1], 1)


if __name__ == "__main__":
    unittest.main()
