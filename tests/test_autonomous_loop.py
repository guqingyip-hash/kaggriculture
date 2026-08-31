import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.run_island_autonomous_loop import (
    _configured_review,
    _manifest_for_cycle,
    _scan_stop,
)


class AutonomousLoopTests(unittest.TestCase):
    def test_manifest_carries_source_and_eight_workers(self) -> None:
        args = type("Args", (), {
            "macro_r1": 8,
            "macro_r2": 8,
            "execution_r1": 4,
            "execution_r2": 4,
            "start_seed": 70000,
            "seed_stride": 100,
            "seeds": 2,
            "opponents": ["pass", "random"],
            "dual_seat": False,
            "workers": 8,
            "migration_count": 1,
            "fixed_executor": "E2_transport_chain",
            "loop_id": "test-loop",
        })()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.jsonl"
            source.write_text("{}\n", encoding="utf-8")
            manifest = _manifest_for_cycle(
                args=args, cycle_index=1, cycle_dir=root / "cycle_001", source_labels=source,
            )
        self.assertEqual(manifest.parameters["rollout_workers"], 8)
        self.assertEqual(manifest.parameters["source_v1_labels"], str(source.resolve()))
        self.assertEqual(manifest.parent_cycle_id, "test-loop-cycle-000")

    def test_stop_scanner_ignores_errors_and_finds_real_score(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "bad_labels.jsonl").write_text(
                json.dumps({"final_score": 200000, "agent_error_turns": 1}) + "\n",
                encoding="utf-8",
            )
            good = root / "good_labels.jsonl"
            good.write_text(
                json.dumps({"final_score": 120001, "agent_error_turns": 0, "episode_id": "x"}) + "\n",
                encoding="utf-8",
            )
            event = _scan_stop(root, 120000)
        self.assertIsNotNone(event)
        self.assertEqual(event["episode_id"], "x")

    def test_llm_requires_all_environment_values(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                _configured_review(True)


if __name__ == "__main__":
    unittest.main()
