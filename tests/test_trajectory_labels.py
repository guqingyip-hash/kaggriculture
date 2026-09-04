import unittest

from farm_agent.trajectory_labels import attach_horizon_labels


class TrajectoryLabelTests(unittest.TestCase):
    def test_attaches_only_observed_future_horizons(self):
        rows = [
            {"day": 0, "money": 3000.0},
            {"day": 1, "money": 2800.0},
            {"day": 3, "money": 4200.0},
        ]

        labelled = attach_horizon_labels(rows, terminal_score=9000.0)

        day_zero = labelled[0]
        self.assertEqual(day_zero["return_t_plus_1"], -200.0)
        self.assertEqual(day_zero["return_t_plus_3"], 1200.0)
        self.assertFalse(day_zero["t_plus_7_available"])
        self.assertIsNone(day_zero["return_t_plus_7"])
        self.assertEqual(day_zero["return_terminal"], 6000.0)

    def test_rejects_duplicate_decision_days(self):
        with self.assertRaises(ValueError):
            attach_horizon_labels(
                [{"day": 0, "money": 1.0}, {"day": 0, "money": 2.0}],
                terminal_score=3.0,
            )


if __name__ == "__main__":
    unittest.main()
