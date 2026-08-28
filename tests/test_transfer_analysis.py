"""Tests for ETO source-arm aggregation."""

import unittest

from scripts.analyze_livestock_transfer_probe import summarize


class TransferAnalysisTests(unittest.TestCase):
    def test_transfer_gain_uses_genome_as_the_unit(self):
        rows = [
            {"source_arm": "target_only", "genome_id": 0, "final_score": 10, "score_difference": 1, "outcome": "loss"},
            {"source_arm": "target_only", "genome_id": 0, "final_score": 30, "score_difference": 3, "outcome": "loss"},
            {"source_arm": "prior", "genome_id": 1, "final_score": 50, "score_difference": 5, "outcome": "win"},
            {"source_arm": "prior", "genome_id": 1, "final_score": 70, "score_difference": 7, "outcome": "win"},
        ]
        report = summarize(rows)
        self.assertEqual(report["arms"]["target_only"]["mean_final_score"], 20)
        self.assertEqual(report["arms"]["prior"]["mean_final_score"], 60)
        self.assertEqual(report["arms"]["prior"]["transfer_gain_final_score"], 40)
        self.assertIn("opponent=unknown|seed=-1|seat=-1", report["by_matched_condition"])
