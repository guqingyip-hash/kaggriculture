"""Contracts for declarative task-level action chains."""

import unittest

from farm_agent.action_chains import (
    DEFAULT_ACTION_CHAINS,
    chain_priority_multiplier,
    select_chain_task,
)
from farm_agent.tasks import Task


def task(kind, value, deadline):
    return Task("%s:0:0" % kind, kind, (0, 0), deadline, value, (kind,))


class ActionChainTests(unittest.TestCase):
    def test_feed_chain_outranks_lower_weighted_crop_task(self):
        selected = select_chain_task(
            DEFAULT_ACTION_CHAINS,
            [task("FEED", 100, 5), task("WATER", 110, 5)],
        )
        self.assertIsNotNone(selected)
        chain, selected_task = selected
        self.assertEqual(chain.name, "feed_herd")
        self.assertEqual(selected_task.kind, "FEED")

    def test_no_compatible_task_returns_none(self):
        self.assertIsNone(select_chain_task(DEFAULT_ACTION_CHAINS, []))

    def test_value_gate_leaves_unnamed_tasks_unchanged(self):
        self.assertEqual(chain_priority_multiplier("BUILD"), 1.0)

    def test_value_gate_prioritizes_feed_chain(self):
        self.assertGreater(
            chain_priority_multiplier("FEED"),
            chain_priority_multiplier("WATER"),
        )
