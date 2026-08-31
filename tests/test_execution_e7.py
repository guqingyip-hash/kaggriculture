import unittest

from farm_agent.execution_profiles import get_execution_profile
from farm_agent.models import FarmPolicy


class GuardedLateChainTests(unittest.TestCase):
    def test_e7_changes_only_after_activation_day(self):
        profile = get_execution_profile("E7_guarded_late_chain")
        prepared = profile.prepare_policy(FarmPolicy(crops=()))
        early = profile.execution_for_day(prepared, 14)
        late = profile.execution_for_day(prepared, 15)
        self.assertEqual(early.chain_commitment_hours, 0)
        self.assertEqual(early.transport_value_threshold, 0.0)
        self.assertEqual(late.chain_commitment_hours, 2)
        self.assertEqual(late.transport_value_threshold, 120.0)
        self.assertEqual(late.task_switch_penalty, 8.0)


if __name__ == "__main__":
    unittest.main()
