"""Deployment contract for the K-008 v5 finalist."""

import unittest

from experiment_agents.economic_v5 import V5_POLICY
from scripts.discover_economy import CANDIDATES


class EconomicV5Tests(unittest.TestCase):
    def test_deployable_policy_matches_screened_finalist(self):
        self.assertEqual(V5_POLICY, CANDIDATES["v5_dense"])


if __name__ == "__main__":
    unittest.main()
