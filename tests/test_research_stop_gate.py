import unittest
from pathlib import Path

from farm_agent.research_stop_gate import apply_candidate_stop_gate, ensure_research_control, is_paused, resume_research


class ResearchStopGateTests(unittest.TestCase):
    def test_pauses_on_zero_error_120k_candidate_and_can_resume(self):
        state = ensure_research_control({})
        state, event = apply_candidate_stop_gate(
            state,
            report={"records": [{"own_score": 120_001, "agent_error_turns": 0, "seed": 7}]},
            report_path=Path("reports/candidate.json"),
        )
        self.assertTrue(is_paused(state))
        self.assertEqual(event["own_score"], 120_001.0)
        self.assertFalse(is_paused(resume_research(state)))

    def test_does_not_pause_for_error_or_subthreshold_score(self):
        state = ensure_research_control({})
        state, event = apply_candidate_stop_gate(
            state,
            report={"records": [{"own_score": 130_000, "agent_error_turns": 1}, {"own_score": 119_999, "agent_error_turns": 0}]},
            report_path=Path("reports/candidate.json"),
        )
        self.assertIsNone(event)
        self.assertFalse(is_paused(state))


if __name__ == "__main__":
    unittest.main()
