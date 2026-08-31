import json
from pathlib import Path
import unittest

from farm_agent.mechanism_probes import build_mechanism_probes


ROOT = Path(__file__).resolve().parents[1]


class MechanismProbeTests(unittest.TestCase):
    def test_existing_macro_and_execution_genes_become_bounded_probes(self):
        aggregate = json.loads((ROOT / "runs/staged_capacity_v5/v5_smoke_aggregate_52001.json").read_text(encoding="utf-8"))
        incumbent = aggregate["rows"][0]["genome"]
        manifest = {
            "schema": "mechanism_experiment_manifest_v1",
            "automatic_parameter_experiments": [
                {"mechanism_id": "cash", "target_layer": "macro", "parameter_values": {"minimum_cash_for_next_ramp": [500, 1500]}},
                {"mechanism_id": "chain", "target_layer": "execution", "parameter_values": {"chain_commitment_hours": [2, 5]}},
            ],
            "code_review_required": [], "rejected": [],
        }
        macro, execution = build_mechanism_probes(manifest, incumbent)
        self.assertGreaterEqual(len(macro["rows"]), 2)
        self.assertGreaterEqual(len(execution["rows"]), 2)
        self.assertEqual(macro["rows"][0]["source_arm"], "incumbent_control")
        self.assertEqual(execution["rows"][0]["source_arm"], "incumbent_control")


if __name__ == "__main__":
    unittest.main()
