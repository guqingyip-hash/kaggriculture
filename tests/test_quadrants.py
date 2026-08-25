"""Tests for quadrant-aware workforce allocation."""

import unittest

from farm_agent.quadrants import (assign_worker_quadrants, prefer_quadrant,
                                  quadrant_of, quadrant_workloads)


class QuadrantTests(unittest.TestCase):
    def test_coordinate_mapping(self):
        self.assertEqual(quadrant_of((0, 0), 10), "NW")
        self.assertEqual(quadrant_of((9, 0), 10), "NE")
        self.assertEqual(quadrant_of((0, 9), 10), "SW")
        self.assertEqual(quadrant_of((9, 9), 10), "SE")

    def test_urgent_plants_attract_workers(self):
        tiles = [["LOCKED"] * 10 for _ in range(10)]
        for y in range(5):
            for x in range(5):
                tiles[y][x] = None
                tiles[y][x + 5] = None
        for x in range(5, 10):
            tiles[0][x] = {"kind": "PLANT", "crop": "MELON",
                           "watered_today": False, "yield_units": 0}
        workloads = quadrant_workloads(tiles)
        self.assertGreater(workloads["NE"], workloads["NW"])
        assignments = assign_worker_quadrants(tiles, 4)
        self.assertIsNone(assignments[0])
        self.assertEqual(assignments[1], "NE")

    def test_preference_avoids_cross_quadrant_trip(self):
        chosen = prefer_quadrant((4, 4), [(5, 4), (4, 0)], 10, "NW")
        self.assertEqual(chosen, (4, 0))


if __name__ == "__main__":
    unittest.main()
