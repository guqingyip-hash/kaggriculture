"""Unit tests for analysis-only selector loss attribution."""

import unittest

from scripts.analyze_selector_loss import build_report, loss_records


def row(*, plan, total_score, returned, seed=1, day=0, opponent="op", seat=0):
    return {
        "seed": seed,
        "opponent": opponent,
        "seat": seat,
        "day": day,
        "strict_partition": "train",
        "final_town_signature": "CENTER",
        "counterfactual_return_from_state": returned,
        "candidate": {
            "name": plan,
            "total_score": total_score,
            "reasons": [plan],
        },
    }


class SelectorLossAnalysisTests(unittest.TestCase):
    def test_one_record_per_decision_point_and_positive_loss_means_worse(self):
        rows = [
            row(plan="baseline_v5", total_score=1, returned=100),
            row(plan="market_scarcity", total_score=9, returned=70),
            row(plan="town_demand", total_score=2, returned=120),
        ]
        records = loss_records(rows)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["selected_plan"], "market_scarcity")
        self.assertEqual(records[0]["oracle_plan"], "town_demand")
        self.assertEqual(records[0]["loss_vs_baseline"], 30)
        self.assertEqual(records[0]["selector_regret"], 50)

    def test_summary_uses_decision_points_not_candidate_rows(self):
        rows = [
            row(plan="baseline_v5", total_score=1, returned=100, day=0),
            row(plan="market_scarcity", total_score=9, returned=70, day=0),
            row(plan="baseline_v5", total_score=1, returned=90, day=5),
            row(plan="market_scarcity", total_score=9, returned=110, day=5),
        ]
        report = build_report(rows)
        self.assertEqual(report["decision_points"], 2)
        self.assertEqual(report["selector_worse_than_baseline_points"], 1)
        self.assertEqual(report["selector_better_than_baseline_points"], 1)
        self.assertEqual(report["mean_loss_vs_baseline"], 5)


if __name__ == "__main__":
    unittest.main()
