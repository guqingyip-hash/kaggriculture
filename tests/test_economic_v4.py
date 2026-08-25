"""Deployment contract for the K-008 v4 finalist."""

import unittest

from experiment_agents.competitive_policies import HIGH_VALUE_LAND2
from experiment_agents.economic_v4 import V4_POLICY


class EconomicV4Tests(unittest.TestCase):
    def test_deployable_policy_matches_screened_finalist(self):
        self.assertEqual(V4_POLICY, HIGH_VALUE_LAND2)


if __name__ == "__main__":
    unittest.main()
