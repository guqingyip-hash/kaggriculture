"""Contract tests for K-006 economy, fertilizer, building and animal components."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from main import ECONOMIC_GOOSE, agent_with_policy


def observation(*, tiles, farmer=(0, 0), day=0, hour=0, money=3000,
                shed=None, inventory=None, prices=None):
    return {
        "player": 0,
        "day": day,
        "hour": hour,
        "market": {
            "prices": prices or {"WHEAT": 25, "CARROT": 35,
                                  "EGG": 50, "FERTILIZER": 100},
            "inventory": {},
        },
        "town": {"unlocked_shops": []},
        "farms": [
            {"money": money, "farmer": list(farmer), "tiles": tiles,
             "hands": [], "hires_today": 0},
            {"money": 3000, "farmer": [0, 0], "tiles": [[None]],
             "hands": []},
        ],
        "private": {
            "shed": shed or {},
            "seeds": {"WHEAT": 0, "CARROT": 0},
            "inventories": [inventory or {}],
        },
    }


class EconomicComponentTests(unittest.TestCase):
    def test_low_price_stock_is_held_but_endgame_liquidates(self):
        low = {"WHEAT": 10, "CARROT": 10, "EGG": 10, "FERTILIZER": 100}
        early = agent_with_policy(
            observation(tiles=[["LOCKED"]], day=10,
                        shed={"CARROT": 4}, prices=low),
            ECONOMIC_GOOSE,
        )
        late = agent_with_policy(
            observation(tiles=[["LOCKED"]], day=27,
                        shed={"CARROT": 4}, prices=low),
            ECONOMIC_GOOSE,
        )
        self.assertNotIn(["SELL", "CARROT", 4], early["market"])
        self.assertIn(["SELL", "CARROT", 4], late["market"])

    def test_builds_required_coop(self):
        action = agent_with_policy(observation(tiles=[[None]]), ECONOMIC_GOOSE)
        self.assertEqual(action["farmer"], ["BUILD_COOP"])

    def test_buys_only_missing_animal(self):
        action = agent_with_policy(observation(tiles=[[None]]), ECONOMIC_GOOSE)
        self.assertIn(["BUY_ANIMAL", "GOOSE", 1], action["market"])
        with_goose = agent_with_policy(
            observation(tiles=[[{"kind": "COOP", "animal": "GOOSE",
                                 "fed_today": True, "cared_today": True,
                                 "yield_units": 0,
                                 "fertilizer_available": False}]]),
            ECONOMIC_GOOSE,
        )
        self.assertFalse(any(order[0] == "BUY_ANIMAL"
                             for order in with_goose["market"]))

    def test_picks_up_and_places_goose(self):
        tiles = [[{"kind": "COOP"}, None], [None, None]]
        pickup = agent_with_policy(
            observation(tiles=tiles, farmer=(0, 0), shed={"GOOSE": 1}),
            ECONOMIC_GOOSE,
        )
        self.assertEqual(pickup["farmer"], ["PICKUP", "GOOSE"])
        place = agent_with_policy(
            observation(tiles=tiles, farmer=(0, 0), inventory={"GOOSE": 1}),
            ECONOMIC_GOOSE,
        )
        self.assertEqual(place["farmer"], ["PLACE", "GOOSE"])

    def test_routes_wheat_to_hungry_goose(self):
        goose = {"kind": "COOP", "animal": "GOOSE", "fed_today": False,
                 "cared_today": False, "yield_units": 0,
                 "fertilizer_available": False}
        action = agent_with_policy(
            observation(tiles=[[goose]], inventory={"WHEAT": 1}),
            ECONOMIC_GOOSE,
        )
        self.assertEqual(action["farmer"], ["FEED"])

    def test_harvests_even_when_hungry_and_no_wheat_exists(self):
        goose = {"kind": "COOP", "animal": "GOOSE", "fed_today": False,
                 "cared_today": False, "yield_units": 2,
                 "fertilizer_available": False}
        action = agent_with_policy(
            observation(tiles=[[goose]], shed={}), ECONOMIC_GOOSE,
        )
        self.assertEqual(action["farmer"], ["HARVEST"])

    def test_routes_fertilizer_to_plant(self):
        plant = {"kind": "PLANT", "crop": "WHEAT", "planted_day": 0,
                 "watered_today": True, "yield_units": 1,
                 "fertilized_until_day": -1}
        action = agent_with_policy(
            observation(tiles=[[plant]], inventory={"FERTILIZER": 1}),
            ECONOMIC_GOOSE,
        )
        self.assertEqual(action["farmer"], ["FERTILIZE"])


if __name__ == "__main__":
    unittest.main()
