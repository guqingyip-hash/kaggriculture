import unittest

from scripts.execute_mechanism_probes import summarize


class MechanismProbeExecutorTests(unittest.TestCase):
    def test_summary_uses_matched_seed_controls(self):
        records = [
            {"probe_kind": "macro", "candidate_id": "macro_0", "is_control": True, "seed": 1, "own_score": 10, "agent_error_turns": 0, "mechanism_id": "control", "varied_gene": None, "varied_value": None},
            {"probe_kind": "macro", "candidate_id": "macro_0", "is_control": True, "seed": 2, "own_score": 20, "agent_error_turns": 0, "mechanism_id": "control", "varied_gene": None, "varied_value": None},
            {"probe_kind": "macro", "candidate_id": "macro_1", "is_control": False, "seed": 1, "own_score": 13, "agent_error_turns": 0, "mechanism_id": "m", "varied_gene": "x", "varied_value": 1},
            {"probe_kind": "macro", "candidate_id": "macro_1", "is_control": False, "seed": 2, "own_score": 18, "agent_error_turns": 0, "mechanism_id": "m", "varied_gene": "x", "varied_value": 1},
        ]
        candidates = {row["candidate_id"]: row for row in summarize(records)}
        self.assertEqual(candidates["macro_1"]["mean_delta_vs_control"], 0.5)
        self.assertEqual(candidates["macro_1"]["positive_delta_fraction"], 0.5)


if __name__ == "__main__":
    unittest.main()
