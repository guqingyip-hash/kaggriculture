"""Fast schema tests for economic mechanism discovery."""

import unittest

from scripts.discover_mechanisms import (
    controlled_policies,
    price_curve_rows,
    static_mechanic_rows,
)


class MechanismDiscoveryTests(unittest.TestCase):
    def test_price_curves_cover_every_product_and_both_sides(self):
        rows = price_curve_rows()
        products = {row["product"] for row in rows}
        self.assertEqual(
            products,
            {"WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON",
             "EGG", "MILK", "WOOL", "FERTILIZER"},
        )
        for product in products:
            sides = {
                row["curve_side"] for row in rows if row["product"] == product
            }
            self.assertEqual(sides, {"scarcity", "glut"})

    def test_static_rows_cover_crop_land_labour_and_town(self):
        factors = {row["factor"] for row in static_mechanic_rows()}
        self.assertEqual(
            factors,
            {"crop_lifecycle", "land_cost", "daily_hire_cost",
             "town_shop_demand"},
        )

    def test_controlled_suite_has_each_requested_ablation_axis(self):
        names = set(controlled_policies())
        self.assertTrue(any(name.startswith("crop_") for name in names))
        self.assertTrue(any(name.startswith("hands_") for name in names))
        self.assertTrue(any(name.startswith("land_") for name in names))
        self.assertTrue(any(name.startswith("sell_") for name in names))
        self.assertTrue(any(name.startswith("animal_") for name in names))


if __name__ == "__main__":
    unittest.main()
