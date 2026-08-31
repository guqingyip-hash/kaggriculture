import unittest
from dataclasses import replace

from farm_agent.execution_profiles import get_execution_profile
from farm_agent.execution_trace import ExecutionTrace
from farm_agent.memory import EpisodeMemory
from farm_agent.models import CropPlan, FarmPolicy
from farm_agent.route_contract import asset_snapshot, build_route_contract, evaluate_milestone
from farm_agent.state import AgentState
from farm_agent.strategy_compiler import compile_strategy
from farm_agent.tasks import PersistentTaskQueue
from farm_agent.unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2


def state(*, tile=None, day=0, hour=0):
    return AgentState(
        player=0, tiles=[[tile]], positions=[(0, 0)], inventories=[{}],
        seeds={}, shed={}, money=3000.0, hires_today=0, day=day, hour=hour,
        market_prices={"WHEAT": 10}, market_inventory={}, unlocked_shops=(),
        unlocked_quadrants=("NW",),
    )


class ExecutionTraceTests(unittest.TestCase):
    def test_trace_observes_same_actions_without_changing_scheduler(self):
        policy = replace(
            FarmPolicy((CropPlan("WHEAT", 1, 10, 4, 20),)),
            global_task_scheduling=True,
        )
        current = state(tile={
            "kind": "PLANT", "crop": "WHEAT", "planted_day": 0,
            "watered_today": False, "yield_units": 0,
        })
        profile = get_execution_profile("E2_transport_chain")
        plain_memory = EpisodeMemory(task_queue=PersistentTaskQueue())
        traced_memory = EpisodeMemory(task_queue=PersistentTaskQueue(), execution_trace=ExecutionTrace())
        plain = profile.assign_unit_actions(state=current, policy=policy, memory=plain_memory)
        traced = profile.assign_unit_actions(state=current, policy=policy, memory=traced_memory)
        self.assertEqual(plain, traced)
        summary = traced_memory.execution_trace.summary()
        self.assertEqual(summary["decision_steps"], 1)
        self.assertEqual(summary["assigned_tasks_total"], 1)


class RouteContractTests(unittest.TestCase):
    def test_contract_covers_stages_and_marks_gap_as_modelled(self):
        strategy = compile_strategy(BASELINE_UNIFIED_GENOME_V2)
        contract = build_route_contract(strategy)
        self.assertEqual(len(contract), 4)
        self.assertEqual(contract[-1].day, 29)
        actual = asset_snapshot(state(day=contract[0].day))
        evaluation = evaluate_milestone(contract[0], actual)
        self.assertEqual(evaluation["confidence"], "modelled_expectation")
        self.assertGreaterEqual(evaluation["modelled_realization_gap"], 0.0)
        self.assertLessEqual(evaluation["modelled_realization_gap"], 1.0)


if __name__ == "__main__":
    unittest.main()
