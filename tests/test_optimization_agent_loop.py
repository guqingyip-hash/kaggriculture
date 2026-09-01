import tempfile
import unittest
from pathlib import Path

from farm_agent.optimization_agent_loop import OptimizationLoopState, route_change


class OptimizationAgentLoopStateTests(unittest.TestCase):
    def phase_change(self):
        return {"change_layer": "phase", "candidate_genome": {"executor_profile": "E2_transport_chain"}}

    def cycle(self):
        return {
            "cycle_id": "loop-cycle-000", "manifest_path": "manifest.json",
            "state_path": "cycle_state.json", "output_dir": "cycle_000",
            "change_layer": "phase",
        }

    def test_validated_change_flows_to_next_cycle(self):
        state = OptimizationLoopState("loop", "runs/loop")
        state.set_pending_change(self.phase_change())
        state.register_cycle(self.cycle())
        state.register_cycle_result({"status": "completed"})
        state.audit_cycle({"complete": True, "agent_error_turns": 0, "max_real_score": 50_000})
        state.complete_review({"change_request": {"change_layer": "search_space", "search_space": {"mode": "expand"}}})
        self.assertEqual(state.stage, "build_cycle")
        self.assertEqual(state.iteration, 1)
        self.assertEqual(state.pending_change["change_layer"], "search_space")
        self.assertEqual(len(state.completed_cycles), 1)

    def test_audit_does_not_stop_for_an_unvalidated_120k_peak(self):
        state = OptimizationLoopState("loop", "runs/loop")
        state.set_pending_change(self.phase_change())
        state.register_cycle(self.cycle())
        state.register_cycle_result({"status": "completed"})
        state.audit_cycle({"complete": True, "agent_error_turns": 0, "max_real_score": 120_000})
        self.assertEqual(state.stage, "review_cycle")

    def test_audit_uses_150k_as_a_fine_search_signal_without_early_stop(self):
        state = OptimizationLoopState("loop", "runs/loop")
        state.set_pending_change(self.phase_change())
        state.register_cycle(self.cycle())
        state.register_cycle_result({"status": "completed"})
        state.audit_cycle({"complete": True, "agent_error_turns": 0, "max_real_score": 150_000})
        self.assertEqual(state.stage, "review_cycle")
        self.assertEqual(state.search_mode, "fine")


    def test_checkpoint_resumes_at_exact_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "loop_state.json")
            state = OptimizationLoopState("loop", directory)
            state.set_pending_change(self.phase_change())
            state.register_cycle(self.cycle())
            state.checkpoint(path)
            loaded = OptimizationLoopState.load(path)
            self.assertEqual(loaded.stage, "run_cycle")
            self.assertEqual(loaded.current_cycle["cycle_id"], "loop-cycle-000")

    def test_incomplete_or_error_data_cannot_reach_review(self):
        state = OptimizationLoopState("loop", "runs/loop")
        state.set_pending_change(self.phase_change())
        state.register_cycle(self.cycle())
        state.register_cycle_result({"status": "completed"})
        state.audit_cycle({"complete": False, "agent_error_turns": 0, "max_real_score": 200_000})
        self.assertEqual(state.stage, "paused")
        self.assertEqual(state.stop_reason, "incomplete_real_rollouts")

    def test_routes_are_causally_isolated(self):
        self.assertEqual(route_change({"change_layer": "macro"}).fixed_layers, ("phase", "execution"))
        self.assertEqual(route_change({"change_layer": "phase"}).experiment_family, "phase_control")
        self.assertEqual(route_change({"change_layer": "execution"}).fixed_layers, ("macro", "phase"))
        route = route_change({"change_layer": "search_space", "search_space": {"gene_groups": ["phase_control"]}})
        self.assertEqual((route.experiment_family, route.fixed_layers), ("phase_control", ("macro", "execution")))


if __name__ == "__main__":
    unittest.main()
