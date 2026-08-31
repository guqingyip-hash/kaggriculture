"""Smoke tests for V2 surrogate feature and artifact compatibility."""

import unittest

from farm_agent.unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2, genome_dict_v2
from farm_agent.unified_surrogate_v2 import fit_bundle, predict


class UnifiedSurrogateV2Tests(unittest.TestCase):
    def test_models_accept_v2_executor_one_hot_features(self):
        genome = genome_dict_v2(BASELINE_UNIFIED_GENOME_V2)
        rows = [
            {"genome": genome, "score_difference": -10.0, "outcome": "loss", "opponent": "a", "seed": 1, "seat": 0},
            {"genome": genome, "score_difference": 10.0, "outcome": "win", "opponent": "a", "seed": 1, "seat": 0},
        ]
        bundle = fit_bundle(rows)
        self.assertIsInstance(predict(bundle["regression"], genome), float)
        self.assertGreaterEqual(predict(bundle["classifier"], genome), 0.0)


if __name__ == "__main__":
    unittest.main()
