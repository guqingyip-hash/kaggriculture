import unittest

from farm_agent.research_evidence import judge_evidence_report


class ResearchEvidenceTests(unittest.TestCase):
    def test_e7_root_cause_is_validated_only_when_two_signals_increase(self):
        report = {
            "schema": "e7_late_pass_root_cause_v1",
            "records": [{"agent_error_turns": 0}],
            "aggregate_root_causes": {
                "E2_transport_chain": {"no_generated_task": 2, "unassigned": 8},
                "E7_guarded_late_chain": {"no_generated_task": 10, "unassigned": 9},
            },
        }
        verdict = judge_evidence_report(topic_id="execution_e7_pass_root_cause", report=report)
        self.assertEqual(verdict.status, "validated")
        self.assertEqual(verdict.measurements["no_generated_task_delta"], 8)

    def test_e7_root_cause_is_inconclusive_without_pass_excess(self):
        report = {
            "schema": "e7_late_pass_root_cause_v1",
            "records": [{"agent_error_turns": 0}],
            "aggregate_root_causes": {
                "E2_transport_chain": {"no_generated_task": 2, "unassigned": 8},
                "E7_guarded_late_chain": {"no_generated_task": 10},
            },
        }
        verdict = judge_evidence_report(topic_id="execution_e7_pass_root_cause", report=report)
        self.assertEqual(verdict.status, "inconclusive")


if __name__ == "__main__":
    unittest.main()
