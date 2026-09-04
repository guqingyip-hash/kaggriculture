"""Tests for cross-cycle data reuse contracts."""

from pathlib import Path
import unittest

from farm_agent.research_data import (
    DAILY_TRAJECTORY_SCHEMA,
    DailyTrajectory,
    build_dataset_manifest,
    canonical_episode,
    canonical_episode_to_trajectory,
    validate_trajectory,
)


def _macro_row() -> dict:
    return {
        "label_schema": "unified_v2_rollout_v1",
        "episode_id": "v2_g2__pass__s42__seat0",
        "policy_schema_version": "unified_v2",
        "strategy_compiler_version": "compiler-test",
        "executor_id": "E2_transport_chain",
        "executor_version": "v1",
        "genome_id": 2,
        "genome": {"wheat_plots": 4, "executor_profile": "E2_transport_chain"},
        "opponent": "pass",
        "seed": 42,
        "seat": 0,
        "final_score": 123.0,
        "opponent_score": 0.0,
        "score_difference": 123.0,
        "outcome": "win",
        "agent_error_turns": 0,
        "source_arm": "livestock_local_mutation",
    }


class ResearchDataTests(unittest.TestCase):
    def test_cycle_id_makes_reused_episode_ids_safe(self):
        row = _macro_row()
        row.pop("label_schema")  # Matches the original unified V2 collector.
        first = canonical_episode(row, cycle_id="cycle-1", label_path=Path("a.jsonl"))
        second = canonical_episode(row, cycle_id="cycle-2", label_path=Path("b.jsonl"))
        self.assertNotEqual(first["episode_uid"], second["episode_uid"])
        self.assertEqual(first["experiment_family"], "macro_phase")
        self.assertEqual(first["source_label_schema"], "unified_v2_rollout_v1")
        self.assertEqual(first["domain_key_source"], "inferred_from_label")
        self.assertEqual(first["genome_hash"], second["genome_hash"])

    def test_manifest_keeps_domains_separate(self):
        macro = canonical_episode(_macro_row(), cycle_id="cycle-1", label_path=Path("a.jsonl"))
        execution_source = _macro_row()
        execution_source.update({
            "label_schema": "execution_matched_rollout_v1",
            "policy_schema_version": None,
            "domain_key": "fixed-macro/E4",
        })
        execution = canonical_episode(execution_source, cycle_id="cycle-2", label_path=Path("b.jsonl"))
        manifest = build_dataset_manifest([macro, execution], source_root=Path("runs"))
        self.assertEqual(manifest["experiment_family_counts"], {"execution": 1, "macro_phase": 1})
        self.assertIn("execution_surrogate", manifest["reuse_rules"])

    def test_trajectory_tolerates_extra_keys_and_rejects_bad_schema(self):
        row = DailyTrajectory(
            episode_uid="ep_1", day=3, money=400.0, land_tiles=12,
            hand_count=2, crop_units=4, livestock_units=1, shed_units=3,
            stage_name="growth", executor_id="E2_transport_chain",
        ).to_record()
        self.assertEqual(row["trajectory_schema"], DAILY_TRAJECTORY_SCHEMA)
        self.assertEqual(validate_trajectory(row)["day"], 3)
        # An extra key on a valid trajectory row is tolerated: the joint V4
        # collector carries an unbounded generic ``features`` vector.
        row["features"] = {"own": {"tile_counts": {"CROP_WHEAT": 1}}}
        validate_trajectory(row)
        # A missing core field or an unknown schema is still rejected.
        broken = dict(row)
        broken.pop("money")
        with self.assertRaises(ValueError):
            validate_trajectory(broken)
        bad_schema = dict(row)
        bad_schema["trajectory_schema"] = "some_other_schema"
        with self.assertRaises(ValueError):
            validate_trajectory(bad_schema)

    def _v4_trajectory(self):
        """A day-1 and day-4 snapshot shaped like a joint V4 rollout's
        ``observation_features`` output with attached horizon labels."""
        day1_features = {
            "step": 24, "day": 1, "hour": 0, "player": 0,
            "own": {"money": 100.0, "hands": 2, "hires_today": 0,
                    "unlocked_quadrants": ["A"],
                    "tile_counts": {"EMPTY": 8, "CROP_WHEAT": 2}},
            "opponent": {"money": 0.0, "hands": 1, "hires_today": 0,
                         "unlocked_quadrants": [], "tile_counts": {"EMPTY": 10}},
            "market_prices": {"WHEAT": 20}, "market_inventory": {},
            "town_shops": [], "shed": {}, "seeds": {"WHEAT": 1},
        }
        day4_features = {
            "step": 96, "day": 4, "hour": 0, "player": 0,
            "own": {"money": 240.0, "hands": 2, "hires_today": 0,
                    "unlocked_quadrants": ["A"],
                    "tile_counts": {"EMPTY": 6, "CROP_WHEAT": 3, "ANIMAL_GOOSE": 1}},
            "opponent": {"money": 0.0, "hands": 1, "hires_today": 0,
                         "unlocked_quadrants": [], "tile_counts": {"EMPTY": 10}},
            "market_prices": {"WHEAT": 20}, "market_inventory": {},
            "town_shops": [], "shed": {}, "seeds": {"WHEAT": 0},
        }
        return [
            {"day": 1, "money": 100.0, "features": day1_features,
             "return_terminal": 9800.0, "terminal_score": 9900.0,
             "t_plus_1_available": True, "t_plus_1_target_day": 2,
             "t_plus_1_future_money": 140.0, "return_t_plus_1": 40.0,
             "t_plus_3_available": True, "t_plus_3_target_day": 4,
             "t_plus_3_future_money": 240.0, "return_t_plus_3": 140.0,
             "t_plus_7_available": False, "t_plus_7_target_day": 8,
             "t_plus_7_future_money": None, "return_t_plus_7": None},
            {"day": 4, "money": 240.0, "features": day4_features,
             "return_terminal": 9660.0, "terminal_score": 9900.0,
             "t_plus_1_available": False, "t_plus_1_target_day": 5,
             "t_plus_1_future_money": None, "return_t_plus_1": None,
             "t_plus_3_available": False, "t_plus_3_target_day": 7,
             "t_plus_3_future_money": None, "return_t_plus_3": None,
             "t_plus_7_available": False, "t_plus_7_target_day": 11,
             "t_plus_7_future_money": None, "return_t_plus_7": None},
        ]

    def _v4_joint_row(self):
        return {
            "label_schema": "joint_v4_rollout_v1",
            "episode_id": "joint_v4_c0001__pass__s400000__seat0",
            "macro_genome": {"route_slots": [{"name": "r0", "stage_count": 5}]},
            "execution_genome": {"chain_mode": "livestock_cycle"},
            "macro_hash": "mh1", "execution_hash": "eh1",
            "mechanism_source": "island_a", "source_island": "A",
            "generation": 3,
            "domain_key": {"experiment": "joint_v4", "macro_schema": "m1",
                           "execution_schema": "e1", "compiler": "c1"},
            "opponent": "pass", "seed": 400000, "seat": 0,
            "final_score": 9900.0, "opponent_score": 0.0,
            "score_difference": 9900.0, "outcome": "win",
            "agent_error_turns": 0,
            "trajectory": self._v4_trajectory(),
        }

    def test_joint_v4_label_canonicalises_without_policy_schema(self):
        canon = canonical_episode(self._v4_joint_row(), cycle_id="g3",
                                  label_path=Path("labels.jsonl"))
        self.assertEqual(canon["source_label_schema"], "joint_v4_rollout_v1")
        self.assertEqual(canon["experiment_family"], "joint_v4")
        self.assertEqual(canon["domain_key_source"], "collector")
        # Separate macro/execution genomes survive the normalisation.
        self.assertEqual(canon["genome"], {"route_slots": [{"name": "r0", "stage_count": 5}]})
        self.assertEqual(canon["execution_genome"], {"chain_mode": "livestock_cycle"})
        # The day-level trajectory is preserved verbatim for later consumers.
        self.assertEqual(len(canon["trajectory"]), 2)
        self.assertEqual(canon["trajectory_schema"], DAILY_TRAJECTORY_SCHEMA)

    def test_trajectory_expansion_builds_daily_rows(self):
        canon = canonical_episode(self._v4_joint_row(), cycle_id="g3",
                                  label_path=Path("labels.jsonl"))
        records = canonical_episode_to_trajectory(canon)
        self.assertEqual(len(records), 2)
        first, second = records[0], records[1]
        self.assertEqual(first["day"], 1)
        self.assertEqual(first["money"], 100.0)
        # Generic features preserved for sequence models.
        self.assertEqual(first["features"]["own"]["tile_counts"]["CROP_WHEAT"], 2)
        # Named scalar slots derived from tile counts.
        self.assertEqual(first["crop_units"], 2)
        self.assertEqual(first["livestock_units"], None)
        self.assertEqual(second["crop_units"], 3)
        self.assertEqual(second["livestock_units"], 1)
        # Horizon label aligned: day+3 future cash on day 1 -> 240.
        self.assertEqual(first["future_score_day_3"], 240.0)
        # Missing horizon stays None (not a fabricated zero).
        self.assertEqual(first["future_score_day_7"], None)
        self.assertEqual(second["future_score_day_1"], None)
        self.assertEqual(second["terminal_score"], 9900.0)


if __name__ == "__main__":
    unittest.main()
