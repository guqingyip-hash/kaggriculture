"""Tests for evaluation aggregation without running full games."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate import (
    MODERN_OPPONENTS,
    OPPONENT_CHOICES,
    PROJECT_ROOT,
    build_report,
    materialize_git_agent,
    report_path,
    resolve_opponents,
    summarize,
)


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            {"opponent": "pass", "score": 10.0, "opponent_score": 0.0,
             "score_difference": 10.0, "outcome": "win", "status": "DONE",
             "elapsed_seconds": 1.0},
            {"opponent": "pass", "score": 6.0, "opponent_score": 6.0,
             "score_difference": 0.0, "outcome": "tie", "status": "DONE",
             "elapsed_seconds": 3.0},
            {"opponent": "starter", "score": 2.0, "opponent_score": 5.0,
             "score_difference": -3.0, "outcome": "loss", "status": "DONE",
             "elapsed_seconds": 2.0},
        ]

    def test_summary_statistics(self):
        result = summarize(self.records)
        self.assertEqual(result["games"], 3)
        self.assertEqual(result["wins"], 1)
        self.assertEqual(result["losses"], 1)
        self.assertEqual(result["ties"], 1)
        self.assertEqual(result["median_score"], 6.0)
        self.assertEqual(result["mean_game_seconds"], 2.0)
        self.assertEqual(result["score_p10"], 2.8)
        self.assertEqual(result["worst_20pct_mean_score"], 2.0)
        self.assertEqual(result["non_loss_rate"], 0.6667)

    def test_report_groups_by_opponent(self):
        report = build_report(self.records, {"name": "test"})
        self.assertEqual(report["by_opponent"]["pass"]["games"], 2)
        self.assertEqual(report["by_opponent"]["starter"]["games"], 1)

    def test_report_path_does_not_expose_absolute_project_path(self):
        self.assertEqual(report_path(PROJECT_ROOT / "main.py"), "main.py")

    def test_builtin_opponent_does_not_need_a_snapshot(self):
        self.assertEqual(resolve_opponents(["starter"], PROJECT_ROOT / "unused"),
                         [("starter", "starter")])

    def test_strong_frozen_pool_is_exposed_by_cli(self):
        self.assertTrue({
            "k004_robust", "k005_fast", "k005_balanced", "k006_economic"
        }.issubset(OPPONENT_CHOICES))

    def test_modern_pool_is_exposed_by_cli(self):
        self.assertTrue(set(MODERN_OPPONENTS).issubset(OPPONENT_CHOICES))

    def test_notebook_opponents_are_in_the_modern_pool(self):
        self.assertTrue({
            "frozen_notebook_public_state",
            "frozen_notebook_shop_guard",
            "frozen_notebook_v16_premium_market",
            "frozen_notebook_v17_market_storage",
            "frozen_notebook_v20_adaptive_multiroute",
            "frozen_notebook_v21_route_portfolio",
        }.issubset(MODERN_OPPONENTS))

    @patch("scripts.evaluate.Path.write_text")
    @patch("scripts.evaluate.Path.mkdir")
    @patch("scripts.evaluate.subprocess.run")
    def test_materializes_champion_from_exact_git_revision(
        self, run_mock, mkdir_mock, write_mock
    ):
        run_mock.return_value = Mock(returncode=0, stdout="def agent(obs):\n    pass\n", stderr="")
        snapshot = materialize_git_agent("abc123", Path("ignored-snapshots"))
        self.assertEqual(snapshot, Path("ignored-snapshots/champion_abc123.py"))
        command = run_mock.call_args.args[0]
        self.assertEqual(command, ["git", "show", "abc123:main.py"])
        mkdir_mock.assert_called_once_with(parents=True, exist_ok=True)
        write_mock.assert_called_once_with("def agent(obs):\n    pass\n", encoding="utf-8")

    @patch("scripts.evaluate.Path.write_text")
    @patch("scripts.evaluate.Path.mkdir")
    @patch("scripts.evaluate.subprocess.run")
    def test_materializes_a_frozen_policy_variant(self, run_mock, mkdir_mock, write_mock):
        run_mock.return_value = Mock(
            returncode=0,
            stdout="POLICY = WHEAT_4\ndef agent(obs):\n    pass\n",
            stderr="",
        )
        snapshot = materialize_git_agent(
            "def456", Path("ignored-snapshots"), "MIXED_2X2"
        )
        self.assertEqual(snapshot, Path("ignored-snapshots/mixed_2x2_def456.py"))
        written_source = write_mock.call_args.args[0]
        self.assertIn("POLICY = MIXED_2X2", written_source)

    @patch("scripts.evaluate.Path.write_text")
    @patch("scripts.evaluate.Path.mkdir")
    @patch("scripts.evaluate.subprocess.run")
    def test_materializes_modular_agent_with_its_package(
        self, run_mock, mkdir_mock, write_mock
    ):
        run_mock.side_effect = [
            Mock(
                returncode=0,
                stdout=(
                    "from farm_agent.models import ROBUST_W4_C2\n"
                    "POLICY = ROBUST_W4_C2\n"
                ),
                stderr="",
            ),
            Mock(
                returncode=0,
                stdout="farm_agent/__init__.py\nfarm_agent/models.py\n",
                stderr="",
            ),
            Mock(returncode=0, stdout="", stderr=""),
            Mock(returncode=0, stdout="VALUE = 1\n", stderr=""),
        ]
        snapshot = materialize_git_agent("mod123", Path("snapshots"))
        self.assertEqual(
            snapshot,
            Path("snapshots/champion_mod123/main.py"),
        )
        commands = [call.args[0] for call in run_mock.call_args_list]
        self.assertIn(
            ["git", "ls-tree", "-r", "--name-only", "mod123", "farm_agent"],
            commands,
        )
        self.assertIn(
            ["git", "show", "mod123:farm_agent/models.py"],
            commands,
        )
        self.assertEqual(write_mock.call_count, 3)


if __name__ == "__main__":
    unittest.main()
