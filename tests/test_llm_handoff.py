"""Contract tests for the mandatory phase-controller LLM handoff."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from farm_agent.llm_handoff import audit_completed_loop


ROUNDS = ("macro_r1", "macro_r2", "execution_r1", "execution_r2")


class LLMHandoffTests(unittest.TestCase):
    def _write_json(self, path: Path, value: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def _make_completed_loop(self, root: Path) -> None:
        self._write_json(root / "autonomous_state.json", {
            "schema": "island_autonomous_loop_v1", "status": "completed", "next_cycle": 3,
        })
        for cycle_index in range(3):
            cycle = root / f"cycle_{cycle_index:03d}"
            results = {}
            for round_name in ROUNDS:
                rows = [{
                    "score": 1000 + cycle_index,
                    "agent_error_turns": 0,
                    "strategy_compiler_version": "compiler_v2_phase_controller",
                }]
                (cycle / f"{round_name}_labels.jsonl").parent.mkdir(parents=True, exist_ok=True)
                (cycle / f"{round_name}_labels.jsonl").write_text(
                    "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
                )
                results[round_name] = {
                    "status": "completed", "episode_count": 1, "agent_error_turns": 0,
                    "metadata": {"max_score": 1000 + cycle_index},
                }
            self._write_json(cycle / "cycle_state.json", {
                "schema": "two_loop_cycle_state_v1", "status": "completed",
                "completed_rounds": list(ROUNDS), "round_results": results,
            })
            for artifact in ("macro_r2_surrogate.json", "execution_r1_surrogate.json"):
                self._write_json(cycle / artifact, {"ok": True})

    def test_completed_phase_controller_loop_passes_handoff_audit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._make_completed_loop(root)
            audit = audit_completed_loop(root, expected_cycles=3)
        self.assertTrue(audit["passed"])
        self.assertEqual(audit["compiler_versions"], ["compiler_v2_phase_controller"])
        self.assertTrue(all(audit["checks"].values()))

    def test_error_or_mixed_compiler_domain_blocks_handoff(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._make_completed_loop(root)
            label = root / "cycle_001" / "macro_r2_labels.jsonl"
            row = json.loads(label.read_text(encoding="utf-8").splitlines()[0])
            row["agent_error_turns"] = 1
            row["strategy_compiler_version"] = "legacy_direct_policy"
            label.write_text(json.dumps(row) + "\n", encoding="utf-8")
            audit = audit_completed_loop(root, expected_cycles=3)
        self.assertFalse(audit["passed"])
        self.assertIn("invalid_round:1:macro_r2", audit["failures"])
        self.assertIn("mixed_or_missing_strategy_compiler_domain", audit["failures"])


if __name__ == "__main__":
    unittest.main()
