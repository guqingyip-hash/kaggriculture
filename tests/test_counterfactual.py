"""Tests for counterfactual candidate labeling.

These tests pin the end-to-end correctness of the Gate 2 collector: every
candidate plan receives a real counterfactual outcome, and the whole pipeline
(restore + memory snapshot + forced execution) is deterministic for a
deterministic opponent. Short 48-step episodes keep the suite fast; nothing
here claims strategy quality.
"""

import math
import unittest

from scripts.generate_counterfactual_dataset import run_episode

LABEL_KEYS = {
    "counterfactual_final_score",
    "counterfactual_opponent_score",
    "counterfactual_score_difference",
    "counterfactual_outcome",
    "counterfactual_return_from_state",
    "branch_steps",
    "is_selected",
    "label_semantics",
}


def passive_opponent(obs):
    return {"farmer": ["PASS"], "hands": [], "market": []}


class CounterfactualLabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = run_episode(
            "passive_test",
            passive_opponent,
            seed=777,
            seat=0,
            decision_days={0},
            episode_steps=48,
        )

    def test_every_candidate_receives_a_counterfactual_label(self):
        self.assertTrue(self.rows)
        for row in self.rows:
            self.assertTrue(LABEL_KEYS.issubset(set(row)))
            self.assertEqual(row["branch_steps"], 48)
            self.assertTrue(
                math.isfinite(row["counterfactual_final_score"])
            )
            self.assertIn(
                row["counterfactual_outcome"], {"win", "loss", "tie"}
            )

    def test_exactly_one_candidate_is_marked_selected(self):
        selected = [row for row in self.rows if row["is_selected"]]
        self.assertEqual(len(selected), 1)
        for row in self.rows:
            if row["is_selected"]:
                self.assertIsNotNone(row["selected_plan_fidelity_gap"])
            else:
                self.assertIsNone(row["selected_plan_fidelity_gap"])

    def test_pipeline_is_deterministic_under_matched_seed(self):
        replay = run_episode(
            "passive_test",
            passive_opponent,
            seed=777,
            seat=0,
            decision_days={0},
            episode_steps=48,
        )
        original_scores = {
            row["candidate"]["name"]: row["counterfactual_final_score"]
            for row in self.rows
        }
        replay_scores = {
            row["candidate"]["name"]: row["counterfactual_final_score"]
            for row in replay
        }
        self.assertEqual(original_scores, replay_scores)

    def test_return_from_state_matches_final_score_minus_money(self):
        for row in self.rows:
            self.assertAlmostEqual(
                row["counterfactual_return_from_state"],
                row["counterfactual_final_score"] - row["money_at_decision"],
            )

    def test_one_day_intervention_labels_resume_the_selector(self):
        rows = run_episode(
            "passive_test",
            passive_opponent,
            seed=778,
            seat=0,
            decision_days={0},
            episode_steps=48,
            intervention_steps=24,
        )
        self.assertEqual(len(rows), len(self.rows))
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(
                row["label_semantics"], "intervene_24_steps_then_replan"
            )
            self.assertEqual(row["branch_steps"], 48)


if __name__ == "__main__":
    unittest.main()
