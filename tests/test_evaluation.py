"""Tests for evaluation aggregation without running full games."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate import PROJECT_ROOT, build_report, report_path, summarize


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

    def test_report_groups_by_opponent(self):
        report = build_report(self.records, {"name": "test"})
        self.assertEqual(report["by_opponent"]["pass"]["games"], 2)
        self.assertEqual(report["by_opponent"]["starter"]["games"], 1)

    def test_report_path_does_not_expose_absolute_project_path(self):
        self.assertEqual(report_path(PROJECT_ROOT / "main.py"), "main.py")


if __name__ == "__main__":
    unittest.main()
