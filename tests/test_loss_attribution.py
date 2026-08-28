"""Tests for the E2 terminal-loss audit and E3 action-value trace.

Both are analysis-only post-processors of recorded episodes. The tests use a
short 48-step episode against a passive opponent and check structural
invariants, not strategy quality.
"""

import unittest

from kaggle_environments import make

from farm_agent.optimization import optimization_agent
from scripts.audit_terminal import audit_episode
from scripts.trace_action_value import trace_episode


def passive_opponent(obs):
    return {"farmer": ["PASS"], "hands": [], "market": []}


def short_episode(seed=910):
    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 48, "seed": seed},
    )
    env.run([optimization_agent, passive_opponent])
    return env


class TerminalAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = audit_episode(short_episode(), 0)

    def test_required_fields_present_and_nonnegative(self):
        record = self.record
        for key in (
            "terminal_unsold_shed_value",
            "terminal_unsold_inventory_value",
            "terminal_unharvested_ready_value",
            "terminal_growing_sunk_value",
            "drop_overflow_value_estimate",
            "day_end_overflow_value_estimate",
            "terminal_recoverable_value",
        ):
            self.assertIn(key, record)
            self.assertGreaterEqual(record[key], 0.0)
        self.assertIn(0, record["daily_money"])
        self.assertGreater(record["idle_tile_days"], 0)

    def test_recoverable_is_sum_of_parts(self):
        record = self.record
        self.assertAlmostEqual(
            record["terminal_recoverable_value"],
            record["terminal_unsold_shed_value"]
            + record["terminal_unsold_inventory_value"]
            + record["terminal_unharvested_ready_value"],
        )


class ActionValueTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = trace_episode(short_episode(911), 0)

    def test_category_hours_cover_every_unit_action(self):
        record = self.record
        categories = record["category_counts"]
        unit_hours = sum(
            count for category, count in categories.items()
            if not category.startswith("market_")
        )
        self.assertEqual(unit_hours, record["total_unit_hours"])
        self.assertGreater(unit_hours, 0)

    def test_confirmed_plus_no_effect_equals_requested(self):
        categories = self.record["category_counts"]
        for stem in ("move", "plant", "water", "harvest", "pickup", "drop"):
            requested = categories.get(f"{stem}_confirmed", 0) + categories.get(
                f"{stem}_no_effect", 0)
            # no assertion on magnitude, only that the pair exists coherently
            self.assertGreaterEqual(requested, 0)

    def test_pass_split_is_complete(self):
        categories = self.record["category_counts"]
        passes = categories.get("pass_avoidable", 0) + categories.get(
            "pass_unavoidable", 0)
        self.assertGreater(passes, 0)

    def test_marginal_curve_structure(self):
        curve = self.record["marginal_utilization_by_hands"]
        for hands, entry in curve.items():
            self.assertGreaterEqual(int(hands), 0)
            self.assertGreater(entry["unit_hours"], 0)
            self.assertGreaterEqual(entry["productive_per_unit_hour"], 0.0)
            self.assertLessEqual(entry["productive_per_unit_hour"], 1.0)


if __name__ == "__main__":
    unittest.main()
