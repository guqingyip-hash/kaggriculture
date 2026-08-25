"""Dependency-free tests for the K-002 wheat baseline."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from main import (BALANCED8_THREE_HANDS, CARROT_4, ECONOMIC_V5, MIXED_2X2,
                  ROBUST_W4_C2, WHEAT_4, CropPlan, POLICY, agent,
                  FarmPolicy, agent_with_policy, assign_unit_actions, fibonacci_hire_cost,
                  shed_access_positions, should_hire)
from experiment_agents.one_hand_challenger import ONE_HAND_POLICY
from experiment_agents.two_hand_challenger import TWO_HAND_POLICY


def plant(planted_day=0, watered=False, yield_units=1):
    return {"kind": "PLANT", "crop": "WHEAT", "planted_day": planted_day,
            "watered_today": watered, "yield_units": yield_units}


def crop_plant(crop, planted_day=0, watered=False, yield_units=1):
    tile = plant(planted_day, watered, yield_units)
    tile["crop"] = crop
    return tile


def observation(*, tiles, farmer, day=0, money=3000.0, seeds=0, shed=0,
                inventory=None, hands=None):
    return {
        "player": 0, "step": day * 24, "day": day, "hour": 0,
        "farms": [
            {"money": money, "farmer": list(farmer), "tiles": tiles,
             "hands": hands or []},
            {"money": 3000.0, "farmer": [0, 0], "tiles": [[None]], "hands": []},
        ],
        "private": {"shed": {"WHEAT": shed}, "seeds": {"WHEAT": seeds},
                    "inventories": [inventory or {}]},
    }


class AgentContractTests(unittest.TestCase):
    def test_contract_has_one_action_per_hand(self):
        action = agent(observation(tiles=[["LOCKED"]], farmer=(0, 0), day=29,
                                   hands=[[1, 1], [2, 2]]))
        self.assertEqual(action["farmer"], ["PASS"])
        self.assertEqual(action["hands"], [["PASS"], ["PASS"]])
        self.assertEqual(action["market"], [])

    def test_default_entrypoint_uses_v5_candidate_planner(self):
        tiles = [[plant(watered=True), None], [None, None]]
        action = agent(observation(tiles=tiles, farmer=(0, 0), seeds=1))
        self.assertEqual(POLICY, ECONOMIC_V5)
        self.assertLessEqual(len(action["market"]), 10)
        seed_orders = [
            order for order in action["market"]
            if order and order[0] == "BUY_SEED"
        ]
        self.assertTrue(seed_orders)
        self.assertIn(seed_orders[0][1], {"MELON", "TOMATO", "STRAWBERRY"})

    def test_legacy_k005_policy_remains_available(self):
        self.assertEqual(
            [(crop.crop, crop.target_plots, crop.harvest_age_days)
             for crop in BALANCED8_THREE_HANDS.crops],
            [("WHEAT", 4, 3), ("CARROT", 4, 3)],
        )
        self.assertEqual(BALANCED8_THREE_HANDS.max_hands_per_day, 3)
        self.assertEqual(BALANCED8_THREE_HANDS.last_hiring_day, 25)

    def test_promoted_policy_matches_3102_finalist(self):
        self.assertEqual(
            [(plan.crop, plan.target_plots, plan.harvest_age_days,
              plan.last_planting_day) for plan in ROBUST_W4_C2.crops],
            [("WHEAT", 4, 4, 24), ("CARROT", 2, 2, 25)],
        )

    def test_daily_hire_cost_uses_fibonacci_sequence(self):
        self.assertEqual([fibonacci_hire_cost(n) for n in range(7)],
                         [1, 1, 2, 3, 5, 8, 13])

    def test_hiring_respects_time_limit_count_and_cash_reserve(self):
        policy = FarmPolicy(
            ROBUST_W4_C2.crops,
            max_hands_per_day=1,
            minimum_cash_after_hire=500,
            last_hiring_day=20,
        )
        self.assertTrue(should_hire(
            money=501, hires_today=0, day=10, hour=0, policy=policy))
        self.assertFalse(should_hire(
            money=500, hires_today=0, day=10, hour=0, policy=policy))
        self.assertFalse(should_hire(
            money=3000, hires_today=1, day=10, hour=0, policy=policy))
        self.assertFalse(should_hire(
            money=3000, hires_today=0, day=10, hour=1, policy=policy))
        self.assertFalse(should_hire(
            money=3000, hires_today=0, day=21, hour=0, policy=policy))

    def test_scheduler_assigns_distinct_current_tiles(self):
        tiles = [[plant(watered=False), None, plant(watered=False)]]
        actions = assign_unit_actions(
            tiles=tiles,
            positions=[(0, 0), (2, 0)],
            inventories=[{}, {}],
            seeds={"WHEAT": 0},
            day=0,
            policy=ROBUST_W4_C2,
        )
        self.assertEqual(actions, [["WATER"], ["WATER"]])

    def test_scheduler_does_not_overplant_crop_target(self):
        one_plot = FarmPolicy((CropPlan("WHEAT", 1, 10, 4, 25),))
        actions = assign_unit_actions(
            tiles=[[None, None]],
            positions=[(0, 0), (1, 0)],
            inventories=[{}, {}],
            seeds={"WHEAT": 2},
            day=0,
            policy=one_plot,
        )
        self.assertEqual(actions, [["PLANT", "WHEAT"], ["PASS"]])

    def test_one_hand_challenger_hires_at_hour_zero(self):
        obs = observation(tiles=[[None]], farmer=(0, 0), money=3000)
        obs["farms"][0]["hires_today"] = 0
        action = agent_with_policy(obs, ONE_HAND_POLICY)
        self.assertEqual(action["market"][0], ["HIRE"])

    def test_two_hand_challenger_requests_both_hires_atomically(self):
        obs = observation(tiles=[[None]], farmer=(0, 0), money=3000)
        obs["farms"][0]["hires_today"] = 0
        action = agent_with_policy(obs, TWO_HAND_POLICY)
        self.assertEqual(action["market"][:2], [["HIRE"], ["HIRE"]])

    def test_two_hand_challenger_keeps_cash_reserve_for_all_hires(self):
        obs = observation(tiles=[[None]], farmer=(0, 0), money=501)
        obs["farms"][0]["hires_today"] = 0
        action = agent_with_policy(obs, TWO_HAND_POLICY)
        self.assertEqual(
            [order for order in action["market"] if order == ["HIRE"]],
            [["HIRE"]],
        )

    def test_waters_current_wheat_before_harvesting(self):
        action = agent_with_policy(
            observation(tiles=[[plant(0, False, 4)]], farmer=(0, 0), day=4),
            WHEAT_4,
        )
        self.assertEqual(action["farmer"], ["WATER"])

    def test_harvests_mature_watered_wheat(self):
        action = agent_with_policy(
            observation(tiles=[[plant(0, True, 5)]], farmer=(0, 0), day=4),
            WHEAT_4,
        )
        self.assertEqual(action["farmer"], ["HARVEST"])

    def test_moves_toward_unwatered_wheat(self):
        tiles = [[plant(), None, None], [None, None, None]]
        action = agent_with_policy(
            observation(tiles=tiles, farmer=(2, 1)), WHEAT_4
        )
        self.assertEqual(action["farmer"], ["WEST"])

    def test_moves_to_shed_instead_of_dropping_in_field(self):
        tiles = [[None for _ in range(10)] for _ in range(10)]
        action = agent(observation(tiles=tiles, farmer=(1, 1), day=4,
                                   inventory={"WHEAT": 5}))
        self.assertEqual(action["farmer"], ["EAST"])

    def test_drops_inventory_at_official_shed_access_tile(self):
        tiles = [[None for _ in range(10)] for _ in range(10)]
        action = agent(observation(tiles=tiles, farmer=shed_access_positions(10)[0],
                                   day=4, inventory={"WHEAT": 5}))
        self.assertEqual(action["farmer"], ["DROP"])

    def test_sells_stored_wheat(self):
        action = agent(observation(tiles=[["LOCKED"]], farmer=(0, 0), day=29, shed=7))
        self.assertEqual(action["market"], [["SELL", "WHEAT", 7]])

    def test_does_not_buy_seeds_too_late_to_harvest(self):
        obs = observation(tiles=[[None]], farmer=(0, 0), day=27)
        obs["hour"] = 1
        obs["step"] += 1
        action = agent(obs)
        self.assertEqual(action["market"], [])

    def test_carrot_policy_uses_official_crop_name_and_seed_price(self):
        obs = observation(tiles=[[None]], farmer=(0, 0), money=80)
        obs["private"]["seeds"] = {"CARROT": 0}
        obs["private"]["shed"] = {"CARROT": 0}
        action = agent_with_policy(obs, CARROT_4)
        self.assertEqual(action["market"], [["BUY_SEED", "CARROT", 4]])

    def test_carrot_policy_harvests_on_day_three_after_watering(self):
        obs = observation(tiles=[[crop_plant("CARROT", 0, True, 4)]],
                          farmer=(0, 0), day=3)
        obs["private"]["seeds"] = {"CARROT": 0}
        obs["private"]["shed"] = {"CARROT": 0}
        action = agent_with_policy(obs, CARROT_4)
        self.assertEqual(action["farmer"], ["HARVEST"])

    def test_mixed_policy_buys_each_crop_deficit(self):
        obs = observation(tiles=[[None]], farmer=(0, 0), money=100)
        obs["private"]["seeds"] = {"WHEAT": 0, "CARROT": 0}
        obs["private"]["shed"] = {"WHEAT": 0, "CARROT": 0}
        action = agent_with_policy(obs, MIXED_2X2)
        self.assertEqual(action["market"], [
            ["BUY_SEED", "WHEAT", 2],
            ["BUY_SEED", "CARROT", 2],
        ])


if __name__ == "__main__":
    unittest.main()
