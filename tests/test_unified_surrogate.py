"""Synthetic contracts for the three surrogate interfaces."""

import unittest
from dataclasses import asdict, replace
from farm_agent.unified_genome import BASELINE_UNIFIED_GENOME
from farm_agent.unified_surrogate import fit_bundle, predict

class UnifiedSurrogateTests(unittest.TestCase):
    def test_bundle_predicts_all_three_outputs(self):
        rows = []
        for i in range(4):
            genome = asdict(replace(BASELINE_UNIFIED_GENOME, target_cows=i))
            rows.append({"genome": genome, "score_difference": float(i * 10 - 10),
                         "outcome": "win" if i >= 2 else "loss", "opponent": "test", "seed": 1, "seat": 0})
        model = fit_bundle(rows)
        genome = rows[-1]["genome"]
        self.assertIsInstance(predict(model["regression"], genome), float)
        self.assertGreaterEqual(predict(model["classifier"], genome), 0.0)
        self.assertLessEqual(predict(model["classifier"], genome), 1.0)
        self.assertIsInstance(predict(model["ranker"], genome), float)

if __name__ == "__main__": unittest.main()
