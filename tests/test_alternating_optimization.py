import unittest

from farm_agent.alternating_optimization import AlternatingStage, RoundEvidence, next_stage


class AlternatingOptimizationTests(unittest.TestCase):
    def test_progresses_only_when_each_gate_has_evidence(self):
        evidence = RoundEvidence(True, 0, 0.3, True, True, 0, True, 0.05)
        self.assertEqual(next_stage(AlternatingStage.MACRO_COLLECTION, evidence), AlternatingStage.MACRO_REVIEW)
        self.assertEqual(next_stage(AlternatingStage.MACRO_REVIEW, evidence), AlternatingStage.EXECUTION_PANEL)
        self.assertEqual(next_stage(AlternatingStage.EXECUTION_PANEL, evidence), AlternatingStage.EXECUTION_REVIEW)
        self.assertEqual(next_stage(AlternatingStage.EXECUTION_REVIEW, evidence), AlternatingStage.REVALIDATION)
        self.assertEqual(next_stage(AlternatingStage.REVALIDATION, evidence), AlternatingStage.MACRO_COLLECTION)

    def test_bad_evidence_stops_the_loop(self):
        evidence = RoundEvidence(True, 0, 0.02, True, False, 0, False)
        self.assertEqual(next_stage(AlternatingStage.MACRO_REVIEW, evidence), AlternatingStage.STOPPED)


if __name__ == "__main__":
    unittest.main()
