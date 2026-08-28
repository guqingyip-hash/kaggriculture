"""Contracts for the shared matched-ablation runner."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.matched_ablation import build_report, episode_features


class MatchedAblationTests(unittest.TestCase):
    def test_report_keeps_variants_separate_without_mutating_globals(self):
        variants = {"baseline": Path("base.py"), "candidate": Path("new.py")}

        def fake_run(name, _path, _opponents, seeds, *_args):
            return [
                {"variant": name, "seed": seed, "elapsed_seconds": 0.1}
                for seed in seeds
            ]

        with patch(
            "scripts.matched_ablation.run_variant", side_effect=fake_run
        ), patch(
            "scripts.matched_ablation.summarize",
            side_effect=lambda rows: {"games": len(rows)},
        ):
            report = build_report(
                variants=variants,
                opponent_names=["frozen"],
                opponents=[("frozen", "agent.py")],
                seeds=[1, 2],
            )

        self.assertEqual(report["variants"], ["baseline", "candidate"])
        self.assertEqual(report["summary"]["baseline"]["games"], 2)
        self.assertEqual(report["summary"]["candidate"]["games"], 2)
        self.assertEqual(len(report["records"]), 4)

    def test_feature_snapshot_excludes_terminal_state(self):
        def observation(money, shops, quadrants):
            return {
                "farms": [
                    {"money": money, "hands": [], "tiles": [[]],
                     "unlocked_quadrants": quadrants},
                    {"money": money + 1, "hands": [], "tiles": [[]],
                     "unlocked_quadrants": ["NW"]},
                ],
                "market": {"prices": {"WHEAT": 25}},
                "town": {"unlocked_shops": shops},
            }
        env = SimpleNamespace(steps=[
            [SimpleNamespace(observation=observation(3000, ["BAKERY"], ["NW"]))] * 2,
            [SimpleNamespace(observation=observation(99999, ["YARN_STORE"], ["NW", "NE"]))] * 2,
        ])
        features = episode_features(env, seat=0, feature_step=0)
        self.assertEqual(features["town_shops"], ["BAKERY"])
        self.assertEqual(features["own_money"], 3000.0)
        self.assertNotIn("own_final_quadrants", features)
        self.assertNotIn("own_final_tiles", features)


if __name__ == "__main__":
    unittest.main()
