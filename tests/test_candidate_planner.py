"""Tests for daily candidate generation and ranking."""

import math
import unittest

from farm_agent.models import ECONOMIC_V5, CropPlan, FarmPolicy
from farm_agent.state import AgentState
from farm_agent.strategy import (
    adjust_harvest_ages,
    generate_candidate_plans,
    maintain_existing_crop_coverage,
    select_candidate_plan,
)


def state(*, shops=(), prices=None, opponent_crop=None, day=3):
    tiles = [[None for _ in range(5)] for _ in range(5)]
    farms = [
        {
            "money": 3000,
            "farmer": [4, 4],
            "hands": [],
            "tiles": tiles,
            "hires_today": 0,
            "unlocked_quadrants": ["NW"],
        },
        {
            "money": 3000,
            "farmer": [4, 4],
            "hands": [],
            "tiles": opponent_crop or tiles,
            "hires_today": 0,
            "unlocked_quadrants": ["NW"],
        },
    ]
    return AgentState.from_observation({
        "player": 0,
        "day": day,
        "hour": 0,
        "farms": farms,
        "private": {"shed": {}, "seeds": {}, "inventories": [{}]},
        "market": {
            "prices": prices or {
                "WHEAT": 25, "CARROT": 35, "TOMATO": 60,
                "STRAWBERRY": 120, "MELON": 250,
            },
            "inventory": {
                "WHEAT": 10000, "CARROT": 10000, "TOMATO": 10000,
                "STRAWBERRY": 10000, "MELON": 10000,
            },
        },
        "town": {"unlocked_shops": list(shops)},
    })


class CandidatePlannerTests(unittest.TestCase):
    def test_generator_produces_diverse_scored_candidates(self):
        plans = generate_candidate_plans(state())
        names = {plan.name for plan in plans}
        self.assertTrue({
            "baseline_v5", "capital_conservative", "land_expansion",
            "town_demand", "market_scarcity", "opponent_hedge",
        }.issubset(names))
        self.assertTrue(all(math.isfinite(plan.total_score) for plan in plans))
        self.assertIn(select_candidate_plan(plans), plans)

    def test_pet_cafe_increases_carrot_target(self):
        plans = generate_candidate_plans(state(shops=("PET_CAFE",)))
        town = next(plan for plan in plans if plan.name == "town_demand")
        carrots = next(
            crop.target_plots for crop in town.policy.crops
            if crop.crop == "CARROT"
        )
        self.assertGreaterEqual(carrots, 6)

    def test_scarcity_candidate_changes_portfolio_order(self):
        prices = {
            "WHEAT": 100, "CARROT": 35, "TOMATO": 60,
            "STRAWBERRY": 120, "MELON": 100,
        }
        plans = generate_candidate_plans(state(prices=prices))
        scarcity = next(plan for plan in plans if plan.name == "market_scarcity")
        self.assertEqual(scarcity.policy.crops[0].crop, "WHEAT")

    def test_baseline_candidate_uses_promoted_policy(self):
        plans = generate_candidate_plans(state())
        baseline = next(plan for plan in plans if plan.name == "baseline_v5")
        self.assertEqual(baseline.policy, ECONOMIC_V5)

    def test_conservative_candidate_can_be_excluded_without_losing_baseline(self):
        plans = generate_candidate_plans(
            state(), allow_capital_conservative=False
        )
        names = {plan.name for plan in plans}
        self.assertNotIn("capital_conservative", names)
        self.assertIn("baseline_v5", names)
        self.assertIn("town_demand", names)

    def test_conservative_candidate_remains_available_for_legacy_generation(self):
        plans = generate_candidate_plans(state(day=0))
        self.assertIn(
            "capital_conservative", {plan.name for plan in plans}
        )

    def test_existing_unselected_crop_is_covered_but_not_replanted(self):
        planner_state = state()
        planner_state.tiles[0][0] = {
            "kind": "PLANT", "crop": "WHEAT", "watered_today": False,
        }
        policy = FarmPolicy((CropPlan("MELON", 2, 80, 12, 17),))
        covered = maintain_existing_crop_coverage(policy, planner_state)
        wheat = next(plan for plan in covered.crops if plan.crop == "WHEAT")
        self.assertEqual(wheat.target_plots, 1)
        self.assertEqual(wheat.last_planting_day, -1)

    def test_harvest_age_experiment_never_precedes_first_yield(self):
        policy = FarmPolicy((CropPlan("WHEAT", 1, 10, 4, 20),))
        adjusted = adjust_harvest_ages(policy, -99)
        self.assertEqual(adjusted.crops[0].harvest_age_days, 2)


if __name__ == "__main__":
    unittest.main()
