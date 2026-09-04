"""V4 surrogate, population and island-EA contracts."""

from dataclasses import asdict, replace
import unittest

from farm_agent.execution_genome_v4 import BASELINE_EXECUTION_GENOME_V4
from farm_agent.macro_genome_v4 import BASELINE_MACRO_GENOME_V4
from farm_agent.surrogate_v4 import fit_bundle, predict
from scripts.generate_v4_population import build
from scripts.run_v4_island_search import next_population


def labels(rows):
    result = []
    for index, row in enumerate(rows):
        result.append({
            "label_schema": "joint_v4_rollout_v1", "candidate_id": row["candidate_id"],
            "macro_genome": row["macro_genome"], "execution_genome": row["execution_genome"],
            "opponent": "pass", "seed": 1, "seat": 0,
            "final_score": 1000 + index * 100, "agent_error_turns": 0,
            "domain_key": {"macro_schema": "macro_v4", "execution_schema": "execution_v4"},
        })
    return result


class V4SearchTests(unittest.TestCase):
    def test_four_island_population_has_exact_size_and_provenance(self):
        rows = build(20, 7, None, None)
        self.assertEqual(len(rows), 20)
        self.assertEqual({name: sum(row["source_island"] == name for row in rows) for name in "ABCD"},
                         {"A": 5, "B": 5, "C": 4, "D": 6})

    def test_surrogate_has_four_heads_and_predicts(self):
        rows = build(20, 8, None, None)
        bundle = fit_bundle(labels(rows), ensemble_size=4)
        prediction = predict(bundle, rows[0]["macro_genome"], rows[0]["execution_genome"])
        self.assertEqual(set(prediction), {"score", "quality_probability", "ranking", "uncertainty"})
        self.assertEqual(len(bundle["uncertainty_ensemble"]), 4)

    def test_surrogate_rejects_old_schema(self):
        rows = build(20, 9, None, None)
        bad = labels(rows); bad[0]["label_schema"] = "macro_v3_rollout_v1"
        with self.assertRaises(ValueError):
            fit_bundle(bad)

    def test_next_generation_preserves_four_islands_and_unique_ids(self):
        rows = build(20, 10, None, None)
        future = next_population(rows, labels(rows), 2, 11, None)
        self.assertEqual(len(future), 20)
        self.assertEqual(len({row["candidate_id"] for row in future}), 20)
        self.assertEqual({name: sum(row["source_island"] == name for row in future) for name in "ABCD"},
                         {"A": 5, "B": 5, "C": 5, "D": 5})


if __name__ == "__main__":
    unittest.main()
