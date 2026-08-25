"""Guards that keep dataset labels separated from model features.

The dataset rows produced by scripts/generate_dataset.py mix three kinds of
fields: decision-time observations (features), behavior records (actions), and
post-episode outcomes (labels). These tests fail if a future edit lets an
outcome field leak into the feature namespace or copies an episode reward onto
unselected candidates.
"""

import unittest

from farm_agent.dataset import partition_axes, serialize_candidate
from farm_agent.strategy import generate_candidate_plans
from farm_agent.telemetry import observation_features
from tests.test_candidate_planner import state as planner_state

LABEL_FIELDS = {
    "final_score",
    "opponent_score",
    "score_difference",
    "outcome",
    "return_from_state",
    "final_town_signature",
}

EPISODE_METADATA_FIELDS = {
    "seed",
    "seat",
    "opponent",
    "environment_version",
    "seed_partition",
    "opponent_partition",
    "town_partition",
    "strict_partition",
}

STATE_KEYS = {
    "step",
    "day",
    "hour",
    "player",
    "own",
    "opponent",
    "market_prices",
    "market_inventory",
    "town_shops",
    "shed",
    "seeds",
}


def _mock_observation():
    return {
        "player": 0,
        "day": 3,
        "hour": 0,
        "farms": [
            {
                "money": 3000,
                "farmer": [4, 4],
                "hands": [],
                "tiles": [[None] * 5 for _ in range(5)],
                "hires_today": 0,
                "unlocked_quadrants": ["NW"],
            },
            {
                "money": 3100,
                "farmer": [4, 4],
                "hands": [],
                "tiles": [[None] * 5 for _ in range(5)],
                "hires_today": 0,
                "unlocked_quadrants": ["NW"],
            },
        ],
        "private": {"shed": {"WHEAT": 2}, "seeds": {"WHEAT": 1}},
        "market": {
            "prices": {"WHEAT": 25},
            "inventory": {"WHEAT": 10000},
        },
        "town": {"unlocked_shops": ["BAKERY"]},
    }


class LabelSeparationTests(unittest.TestCase):
    def test_state_features_match_exact_key_whitelist(self):
        features = observation_features(_mock_observation())
        self.assertEqual(set(features), STATE_KEYS)

    def test_state_features_contain_no_label_or_metadata_field(self):
        features = observation_features(_mock_observation())
        # "opponent" is an intentional name collision: a feature section
        # (opponent farm snapshot) and episode metadata (opponent name).
        forbidden = LABEL_FIELDS | (EPISODE_METADATA_FIELDS - {"opponent"})
        self.assertFalse(forbidden & set(features))
        for section in ("own", "opponent"):
            self.assertFalse(LABEL_FIELDS & set(features[section]))

    def test_serialized_candidates_carry_no_episode_outcome(self):
        plans = generate_candidate_plans(planner_state())
        for plan in plans:
            record = serialize_candidate(plan)
            self.assertFalse(LABEL_FIELDS & set(record))
            self.assertFalse(LABEL_FIELDS & set(record["policy"]))
            self.assertEqual(set(record), {
                "name", "analytic_score", "rollout_score", "total_score",
                "reasons", "policy",
            })

    def test_episode_group_shares_one_partition_set(self):
        first = partition_axes(
            seed=24500, opponent="modern_town_demand", town_signature="BAKERY:1"
        )
        for _ in range(30):
            again = partition_axes(
                seed=24500,
                opponent="modern_town_demand",
                town_signature="BAKERY:1",
            )
            self.assertEqual(first, again)

    def test_strict_partition_is_episode_level_not_row_level(self):
        partitions = partition_axes(
            seed=24500, opponent="modern_town_demand", town_signature="BAKERY:1"
        )
        self.assertIn(partitions["strict_partition"], {
            "train", "validation", "test",
        })
        axes = {
            partitions["seed_partition"],
            partitions["opponent_partition"],
            partitions["town_partition"],
        }
        expected = (
            "test" if "test" in axes
            else "validation" if "validation" in axes
            else "train"
        )
        self.assertEqual(partitions["strict_partition"], expected)


if __name__ == "__main__":
    unittest.main()
