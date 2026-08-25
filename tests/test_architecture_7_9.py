"""Tests for Router, Action validator, and episode memory."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from main import (EpisodeMemory, next_route_action, observe_opponent,
                  opponent_change, validate_market_actions,
                  validate_submission, validate_unit_action)


class RouterTests(unittest.TestCase):
    def test_router_returns_first_shortest_step(self):
        tiles = [[None] * 3 for _ in range(3)]
        self.assertEqual(next_route_action(tiles, (0, 0), (2, 2)), ["EAST"])

    def test_router_stays_inside_irregular_board(self):
        self.assertEqual(next_route_action([[None]], (0, 0), (0, 0)), ["PASS"])


class ValidatorTests(unittest.TestCase):
    def test_invalid_and_out_of_bounds_unit_actions_become_pass(self):
        tiles = [[None]]
        self.assertEqual(validate_unit_action(
            ["WEST"], position=(0, 0), tiles=tiles), ["PASS"])
        self.assertEqual(validate_unit_action(
            ["TELEPORT"], position=(0, 0), tiles=tiles), ["PASS"])

    def test_market_validator_limits_and_removes_bad_orders(self):
        actions = [["SELL", "WHEAT", 1], ["SELL", "WHEAT", 0],
                   ["UNKNOWN"], *([["HIRE"]] * 20)]
        valid = validate_market_actions(actions)
        self.assertEqual(valid[0], ["SELL", "WHEAT", 1])
        self.assertLessEqual(len(valid), 10)

    def test_validator_preserves_official_buy_land_action(self):
        self.assertEqual(validate_market_actions([["BUY_LAND"]]), [["BUY_LAND"]])

    def test_validator_rejects_wrong_market_item_type(self):
        self.assertEqual(
            validate_market_actions([["BUY_ANIMAL", "WHEAT", 1]]), []
        )

    def test_submission_matches_exact_hand_count(self):
        result = validate_submission(
            {"farmer": ["PASS"], "hands": [["PASS"], ["PASS"]],
             "market": []},
            positions=[(0, 0), (0, 0)], tiles=[[None]],
        )
        self.assertEqual(len(result["hands"]), 1)


class MemoryTests(unittest.TestCase):
    @staticmethod
    def observation(step, wheat_price, rival_money):
        return {
            "step": step, "player": 0,
            "market": {"prices": {"WHEAT": wheat_price}},
            "farms": [{"money": 3000}, {"money": rival_money}],
        }

    def test_memory_tracks_price_and_opponent_changes(self):
        memory = EpisodeMemory()
        memory.observe(self.observation(0, 25, 3000))
        memory.observe(self.observation(1, 27, 3100))
        self.assertEqual(memory.price_changes["WHEAT"], 2)
        self.assertEqual(memory.opponent_money, [3000.0, 3100.0])

    def test_memory_resets_when_new_episode_starts(self):
        memory = EpisodeMemory()
        memory.observe(self.observation(5, 25, 3000))
        memory.record_submission({"farmer": ["WATER"], "hands": [], "market": []})
        memory.observe(self.observation(0, 30, 2900))
        self.assertEqual(memory.observations, 1)
        self.assertEqual(memory.action_counts, {})

    def test_public_opponent_observer_counts_strategy_signals(self):
        obs = {
            "player": 0,
            "farms": [
                {"money": 3000, "tiles": [], "hands": []},
                {
                    "money": 2500,
                    "hands": [[1, 1], [2, 2]],
                    "unlocked_quadrants": ["NW", "NE"],
                    "tiles": [[
                        {"kind": "PLANT", "crop": "WHEAT"},
                        {"kind": "COOP", "animal": "GOOSE"},
                    ]],
                },
            ],
        }
        snapshot = observe_opponent(obs)
        self.assertEqual(snapshot.money, 2500)
        self.assertEqual(snapshot.hands, 2)
        self.assertEqual(snapshot.unlocked_land, 2)
        self.assertEqual(snapshot.crops, {"WHEAT": 1})
        self.assertEqual(snapshot.structures, {"COOP": 1})
        self.assertEqual(snapshot.animals, {"GOOSE": 1})

    def test_opponent_change_detects_new_crop_animal_and_land(self):
        previous = observe_opponent({
            "player": 0,
            "farms": [{}, {"money": 3000, "hands": [],
                            "unlocked_quadrants": ["NW"], "tiles": [[None]]}],
        })
        current = observe_opponent({
            "player": 0,
            "farms": [{}, {"money": 2600, "hands": [[0, 0]],
                            "unlocked_quadrants": ["NW", "NE"],
                            "tiles": [[{"kind": "COOP", "animal": "GOOSE"}]]}],
        })
        change = opponent_change(previous, current)
        self.assertEqual(change.money_delta, -400)
        self.assertEqual(change.hands_delta, 1)
        self.assertEqual(change.unlocked_land_delta, 1)
        self.assertEqual(change.animal_deltas, {"GOOSE": 1})


if __name__ == "__main__":
    unittest.main()
