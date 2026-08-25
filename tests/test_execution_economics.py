"""Tests for workload-aware hiring and capacity-gated expansion."""

import unittest

from experiment_agents.economic_v6_execution import V6_POLICY
from farm_agent.economics import estimated_required_hands, market_actions


def initial_board():
    return [
        [None if x < 5 and y < 5 else "LOCKED" for x in range(10)]
        for y in range(10)
    ]


class ExecutionEconomicsTests(unittest.TestCase):
    def test_opening_hires_for_expected_affordable_work_not_hard_cap(self):
        hands = estimated_required_hands(
            tiles=initial_board(), seeds={}, money=3000, policy=V6_POLICY
        )
        self.assertEqual(hands, 3)

    def test_low_daily_workload_does_not_hire_idle_hands(self):
        tiles = initial_board()
        for x in range(5):
            tiles[0][x] = {
                "kind": "PLANT", "crop": "MELON", "planted_day": 0,
                "watered_today": False, "yield_units": 1,
            }
        no_growth_policy = V6_POLICY.__class__(
            crops=tuple(), max_hands_per_day=8,
            workload_based_hiring=True, productive_hours_per_unit=20,
        )
        hands = estimated_required_hands(
            tiles=tiles, seeds={}, money=1500, policy=no_growth_policy
        )
        self.assertEqual(hands, 0)

    def test_empty_opening_land_is_not_bought_before_capacity_is_used(self):
        orders = market_actions(
            money=3000, shed={}, seeds={}, tiles=initial_board(), day=0,
            hour=0, hires_today=0, policy=V6_POLICY,
            unlocked_quadrants=("NW",),
        )
        self.assertNotIn(["BUY_LAND"], orders)
        self.assertEqual(sum(order == ["HIRE"] for order in orders), 3)
        self.assertLessEqual(len(orders), 10)

    def test_market_order_budget_is_never_exceeded(self):
        orders = market_actions(
            money=100000, shed={"MELON": 100, "TOMATO": 100}, seeds={},
            tiles=initial_board(), day=0, hour=0, hires_today=0,
            policy=V6_POLICY, unlocked_quadrants=("NW",),
        )
        self.assertLessEqual(len(orders), 10)


if __name__ == "__main__":
    unittest.main()
