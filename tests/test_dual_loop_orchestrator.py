"""Contracts for the resumable two-loop research controller."""

from pathlib import Path
import tempfile
import unittest

from farm_agent.dual_loop_orchestrator import (
    CycleBudget,
    CycleManifest,
    CycleState,
    ReviewDecision,
    RoundResult,
    TwoLoopResearchOrchestrator,
)


class TwoLoopOrchestratorTests(unittest.TestCase):
    def manifest(self, output_dir: str) -> CycleManifest:
        return CycleManifest(
            cycle_id="cycle_test_1",
            outer_iteration=0,
            output_dir=output_dir,
            opponents=("opponent_a",),
            seeds=(1, 2),
            budget=CycleBudget(2, 2, 2, 2),
        )

    def test_round_order_and_checkpoint(self) -> None:
        calls = []

        def runner(round_name, manifest, state):
            calls.append(round_name)
            return RoundResult(round_name, "completed", candidate_count=2, episode_count=4)

        with tempfile.TemporaryDirectory() as directory:
            manifest = self.manifest(directory)
            state = TwoLoopResearchOrchestrator(runner=runner).run_cycle(manifest)
            self.assertEqual(calls, ["macro_r1", "macro_r2", "execution_r1", "execution_r2"])
            self.assertEqual(state.status, "completed")
            self.assertEqual(state.completed_rounds, list(("macro_r1", "macro_r2", "execution_r1", "execution_r2")))
            self.assertTrue(Path(directory, "cycle_manifest.json").exists())
            self.assertTrue(Path(directory, "cycle_state.json").exists())

    def test_resume_skips_completed_rounds(self) -> None:
        calls = []

        def runner(round_name, manifest, state):
            calls.append(round_name)
            return RoundResult(round_name, "completed", episode_count=1)

        with tempfile.TemporaryDirectory() as directory:
            manifest = self.manifest(directory)
            path = Path(directory, "cycle_state.json")
            initial = CycleState(manifest.cycle_id, 0, completed_rounds=["macro_r1"])
            initial.round_results["macro_r1"] = RoundResult("macro_r1", "completed").to_dict()
            initial.checkpoint(path)
            result = TwoLoopResearchOrchestrator(runner=runner).run_cycle(
                manifest, state=CycleState.load(path), state_path=path
            )
            self.assertEqual(calls, ["macro_r2", "execution_r1", "execution_r2"])
            self.assertEqual(result.status, "completed")

    def test_failed_round_pauses_and_does_not_continue(self) -> None:
        calls = []

        def runner(round_name, manifest, state):
            calls.append(round_name)
            return RoundResult(round_name, "failed", message="contract failed")

        with tempfile.TemporaryDirectory() as directory:
            result = TwoLoopResearchOrchestrator(runner=runner).run_cycle(self.manifest(directory))
            self.assertEqual(result.status, "failed")
            self.assertEqual(calls, ["macro_r1"])
            self.assertEqual(result.stop_reason, "contract failed")

    def test_review_is_structured_and_conservative(self) -> None:
        def runner(round_name, manifest, state):
            return RoundResult(round_name, "completed", episode_count=1)

        def review(manifest, state, results):
            self.assertEqual(len(results), 4)
            return ReviewDecision("pause", "insufficient_evidence", "collect held-out labels")

        with tempfile.TemporaryDirectory() as directory:
            result = TwoLoopResearchOrchestrator(runner=runner, review=review).run_cycle(self.manifest(directory))
            self.assertEqual(result.status, "pause")
            self.assertEqual(result.review["decision"], "pause")

    def test_llm_review_is_converted_to_typed_decision(self) -> None:
        class FakeModel:
            def complete_json(self, *, system, task, payload):
                return {"review": {
                    "decision": "continue",
                    "primary_bottleneck": "macro",
                    "next_high_level_hypothesis": "increase livestock capacity",
                    "required_controls": ["held-out seeds"],
                }}

        from farm_agent.dual_loop_orchestrator import LLMReviewAgent
        review = LLMReviewAgent(FakeModel())
        manifest = self.manifest("runs/test_cycle")
        state = CycleState(manifest.cycle_id, manifest.outer_iteration)
        results = tuple(RoundResult(name, "completed") for name in ("macro_r1", "macro_r2", "execution_r1", "execution_r2"))
        decision = review(manifest, state, results)
        self.assertEqual(decision.primary_bottleneck, "macro")
        self.assertEqual(decision.required_controls, ("held-out seeds",))

    def test_manifest_round_trip_preserves_parameters(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = self.manifest(directory)
            # Parameters are the extension point for runner-specific paths;
            # they must survive checkpoint/manifest serialization.
            from dataclasses import replace
            enriched = replace(manifest, parameters={"source_v1_labels": "labels.jsonl"})
            path = Path(directory, "manifest.json")
            enriched.write(path)
            loaded = type(manifest).from_dict(__import__("json").loads(path.read_text(encoding="utf-8")))
            self.assertEqual(loaded.parameters["source_v1_labels"], "labels.jsonl")

    def test_budget_rejects_zero(self) -> None:
        with self.assertRaises(ValueError):
            CycleBudget(0, 1, 1, 1).validate()


if __name__ == "__main__":
    unittest.main()
