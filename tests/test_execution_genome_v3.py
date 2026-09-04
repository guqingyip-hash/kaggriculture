"""Contract tests for searchable action-chain and worker-role execution genes."""

from dataclasses import asdict, replace
import random
import unittest

from farm_agent.execution_genome import (
    E2_EXECUTION_GENOME,
    ExecutionGenomeV3,
    execution_genome_v3_from_dict,
    execution_options_v3,
    mutate_execution_genome_v3,
    random_execution_genome_v3,
    worker_task_multipliers,
)
from farm_agent.execution_profiles import execution_profile_from_genome_v3
from farm_agent.models import CropPlan, FarmPolicy
from farm_agent.models import AnimalPlan
from farm_agent.tasks import PersistentTaskQueue, Task, generate_tasks


class ExecutionGenomeV3Tests(unittest.TestCase):
    def test_every_discrete_gene_maps_to_real_scheduler_options(self):
        genome = ExecutionGenomeV3(
            scheduler=replace(E2_EXECUTION_GENOME, transport_value_threshold=150),
            chain_mode="livestock_cycle",
            worker_role_mode="crop_livestock_split",
            interrupt_policy="finish_chain",
            transport_chain_mode="value_gated",
        )
        options = execution_options_v3(genome)
        self.assertGreater(options.task_switch_penalty, 0)
        self.assertGreaterEqual(options.chain_commitment_hours, 3)
        self.assertTrue(options.transport_priority)
        self.assertEqual(options.worker_role_mode, "crop_livestock_split")
        self.assertGreater(dict(options.task_priority_multipliers)["FEED"], 1.0)

    def test_chain_mode_changes_real_queue_assignment(self):
        queue = PersistentTaskQueue(tasks={
            "crop": Task("crop", "HARVEST", (0, 1), 100, 100.0, ("HARVEST",)),
            "animal": Task("animal", "FEED", (1, 0), 100, 95.0, ("FEED",)),
        })
        balanced = queue.assign(positions=[(0, 0)], current_step=0, persistent_bonus=0)
        self.assertEqual(balanced[0].task_id, "crop")
        queue.assignments.clear()
        livestock = queue.assign(
            positions=[(0, 0)], current_step=0, persistent_bonus=0,
            task_priority_multipliers={"FEED": 1.45, "HARVEST": 0.92},
        )
        self.assertEqual(livestock[0].task_id, "animal")

    def test_roles_change_real_two_worker_assignment(self):
        queue = PersistentTaskQueue(tasks={
            "crop": Task("crop", "HARVEST", (0, 1), 100, 100.0, ("HARVEST",)),
            "animal": Task("animal", "FEED", (1, 0), 100, 100.0, ("FEED",)),
        })
        assigned = queue.assign(
            positions=[(0, 0), (1, 1)], current_step=0, persistent_bonus=0,
            unit_task_multipliers=worker_task_multipliers("crop_livestock_split", 2),
        )
        self.assertEqual(assigned[0].task_id, "crop")
        self.assertEqual(assigned[1].task_id, "animal")

    def test_custom_profile_preserves_macro_policy(self):
        macro = FarmPolicy((CropPlan("WHEAT", 3, 10, 4, 20),))
        profile = execution_profile_from_genome_v3(ExecutionGenomeV3(chain_mode="crop_finish"))
        effective = profile.prepare_policy(macro)
        self.assertEqual(effective.crops, macro.crops)
        self.assertEqual(dict(effective.execution.task_priority_multipliers)["HARVEST"], 1.30)

    def test_population_mutation_and_dict_schema_are_legal(self):
        genome = random_execution_genome_v3(random.Random(7))
        changed = mutate_execution_genome_v3(genome, random.Random(8), rate=1.0)
        self.assertIsInstance(execution_genome_v3_from_dict(asdict(changed)), ExecutionGenomeV3)
        data = asdict(changed)
        data.pop("chain_mode")
        with self.assertRaises(ValueError):
            execution_genome_v3_from_dict(data)

    def test_reservation_strength_changes_real_task_retention(self):
        queue = PersistentTaskQueue(
            tasks={
                "old": Task("old", "HARVEST", (0, 1), 100, 90.0, ("HARVEST",)),
                "new": Task("new", "WATER", (1, 0), 100, 100.0, ("WATER",)),
            },
            assignments={0: "old"},
            assignment_started_steps={0: 0},
        )
        no_reservation = queue.assign(
            positions=[(0, 0)], current_step=1, persistent_bonus=0,
            reservation_retention_bonus=0,
        )
        self.assertEqual(no_reservation[0].task_id, "new")
        queue.assignments = {0: "old"}
        queue.assignment_started_steps = {0: 0}
        retained = queue.assign(
            positions=[(0, 0)], current_step=1, persistent_bonus=0,
            reservation_retention_bonus=50,
        )
        self.assertEqual(retained[0].task_id, "old")

    def test_delivery_pickup_and_build_are_global_tasks(self):
        tiles = [[None for _ in range(4)] for _ in range(4)]
        policy = FarmPolicy(
            (CropPlan("WHEAT", 1, 10, 4, 20),),
            animals=(AnimalPlan("COW", "PASTURE", 1, buy_feed=True),),
        )
        tasks = generate_tasks(
            tiles=tiles, seeds={}, day=2, hour=0, policy=policy,
            prices={"TOMATO": 100}, positions=[(0, 0)],
            inventories=[{"TOMATO": 2}], shed={"COW": 1},
        )
        kinds = {task.kind for task in tasks}
        self.assertIn("DELIVER_TO_SHED", kinds)
        self.assertIn("BUILD_STRUCTURE", kinds)
        # No empty pasture exists yet, so placement / pickup become tasks on
        # the next refresh after construction; no impossible PLACE is emitted.
        self.assertNotIn("PLACE_ANIMAL", kinds)

        placed_tiles = [[None for _ in range(4)] for _ in range(4)]
        placed_tiles[0][0] = {"kind": "PASTURE"}
        pickup_tasks = generate_tasks(
            tiles=placed_tiles, seeds={}, day=2, hour=0, policy=policy,
            prices={}, positions=[(1, 1)], inventories=[{}], shed={"COW": 1},
        )
        self.assertIn("PICKUP_ANIMAL", {task.kind for task in pickup_tasks})
        place_tasks = generate_tasks(
            tiles=placed_tiles, seeds={}, day=2, hour=0, policy=policy,
            prices={}, positions=[(1, 1)], inventories=[{"COW": 1}], shed={},
        )
        self.assertIn("PLACE_ANIMAL", {task.kind for task in place_tasks})


if __name__ == "__main__":
    unittest.main()
