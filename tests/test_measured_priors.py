"""Tests for measured family priors and the market_storage family."""

import unittest

from farm_agent.state import AgentState
from farm_agent.strategy import generate_candidate_plans


def state(day=3):
    tiles = [[None for _ in range(5)] for _ in range(5)]
    farm = {
        "money": 30000,
        "farmer": [4, 4],
        "hands": [],
        "tiles": tiles,
        "hires_today": 0,
        "unlocked_quadrants": ["NW"],
    }
    return AgentState.from_observation({
        "player": 0,
        "day": day,
        "hour": 0,
        "farms": [farm, dict(farm)],
        "private": {"shed": {}, "seeds": {}, "inventories": [{}]},
        "market": {"prices": {}, "inventory": {}},
        "town": {"unlocked_shops": []},
    })


class MeasuredPriorTests(unittest.TestCase):
    def test_market_storage_is_in_the_default_pool(self):
        plans = generate_candidate_plans(state())
        self.assertIn("market_storage", {plan.name for plan in plans})

    def test_measured_priors_order_the_diverse_pool(self):
        plans = generate_candidate_plans(
            state(),
            allow_livestock_annuity=True,
            allow_v16_bootstrap=True,
            v16_bootstrap_variant="wheat_only",
        )
        totals = {plan.name: plan.total_score for plan in plans}
        # Measured champion-margin order: wheat-led bootstrap > baseline V5
        # > livestock annuity, despite the analytic score ranking them in
        # reverse.
        self.assertGreater(
            totals["v16_bootstrap_livestock"], totals["baseline_v5"]
        )
        self.assertGreater(
            totals["baseline_v5"], totals["livestock_annuity"]
        )

    def test_families_without_priors_keep_raw_analytic_total(self):
        plans = generate_candidate_plans(state())
        town = next(plan for plan in plans if plan.name == "town_demand")
        self.assertAlmostEqual(
            town.total_score,
            0.65 * town.analytic_score + 0.35 * town.rollout_score,
        )


if __name__ == "__main__":
    unittest.main()
