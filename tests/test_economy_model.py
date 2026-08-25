"""Tests for economic projections and episode diagnostics."""

import unittest

from farm_agent.economy_model import projected_crop_profit, projected_land_profit
from farm_agent.models import CropPlan


class EconomyModelTests(unittest.TestCase):
    def test_melon_margin_dominates_wheat_at_base_prices(self):
        melon = CropPlan("MELON", 1, 80, 12, 17)
        wheat = CropPlan("WHEAT", 1, 10, 4, 25)
        self.assertGreater(
            projected_crop_profit(melon, current_price=250, remaining_days=12),
            projected_crop_profit(wheat, current_price=25, remaining_days=12),
        )

    def test_opponent_supply_reduces_projection(self):
        melon = CropPlan("MELON", 1, 80, 12, 17)
        clear = projected_crop_profit(melon, current_price=250, remaining_days=12)
        crowded = projected_crop_profit(
            melon, current_price=250, remaining_days=12, opponent_plots=20
        )
        self.assertLess(crowded, clear)

    def test_late_land_purchase_is_rejected(self):
        melon = CropPlan("MELON", 1, 80, 12, 17)
        estimate = projected_land_profit(
            (melon,), prices={"MELON": 250}, remaining_days=5,
            land_cost=4000, usable_new_plots=25,
        )
        self.assertLess(estimate, 0)


if __name__ == "__main__":
    unittest.main()
