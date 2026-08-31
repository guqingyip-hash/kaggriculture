"""Compile accepted mechanism interventions into bounded V5/execution probes."""

from __future__ import annotations

from dataclasses import asdict
import json
from typing import Any

from .execution_genome import E2_EXECUTION_GENOME, execution_genome_from_dict
from .mechanism_transfer import EXECUTION_GENES, MACRO_GENES
from .staged_capacity_v5 import staged_genome_v5_dict, staged_genome_v5_from_dict


def _key(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def build_mechanism_probes(experiment_manifest: dict, incumbent_v5: dict) -> tuple[dict, dict]:
    if experiment_manifest.get("schema") != "mechanism_experiment_manifest_v1":
        raise ValueError("expected mechanism_experiment_manifest_v1")
    incumbent = staged_genome_v5_dict(staged_genome_v5_from_dict(incumbent_v5))
    macro_rows = [{
        "genome_id": 0, "source_arm": "incumbent_control", "capacity_band": "mechanism_probe",
        "mechanism_id": "control", "varied_gene": None, "varied_value": None, "genome": incumbent,
    }]
    execution_control = asdict(E2_EXECUTION_GENOME)
    execution_rows = [{
        "execution_id": 0, "source_arm": "incumbent_control", "mechanism_id": "control",
        "varied_gene": None, "varied_value": None, "genome": execution_control,
    }]
    seen_macro, seen_execution = {_key(incumbent)}, {_key(execution_control)}
    for experiment in experiment_manifest["automatic_parameter_experiments"]:
        layer = experiment["target_layer"]
        for gene, values in experiment["parameter_values"].items():
            if layer in {"macro", "both"} and gene in MACRO_GENES:
                for value in values:
                    candidate = json.loads(json.dumps(incumbent))
                    if gene in candidate and gene not in {"base", "schema_version"}:
                        candidate[gene] = value
                    else:
                        candidate["base"][gene] = value
                    candidate = staged_genome_v5_dict(staged_genome_v5_from_dict(candidate))
                    identity = _key(candidate)
                    if identity not in seen_macro:
                        seen_macro.add(identity)
                        macro_rows.append({
                            "genome_id": len(macro_rows), "source_arm": f"llm_eto_{experiment['mechanism_id']}",
                            "capacity_band": "mechanism_probe", "mechanism_id": experiment["mechanism_id"],
                            "varied_gene": gene, "varied_value": value, "genome": candidate,
                        })
            if layer in {"execution", "both"} and gene in EXECUTION_GENES:
                for value in values:
                    candidate = {**execution_control, gene: value}
                    candidate = asdict(execution_genome_from_dict(candidate))
                    identity = _key(candidate)
                    if identity not in seen_execution:
                        seen_execution.add(identity)
                        execution_rows.append({
                            "execution_id": len(execution_rows), "source_arm": f"llm_eto_{experiment['mechanism_id']}",
                            "mechanism_id": experiment["mechanism_id"], "varied_gene": gene,
                            "varied_value": value, "genome": candidate,
                        })
    return (
        {"schema_version": "staged_capacity_v5", "kind": "llm_eto_macro_probes", "fixed_executor": "E2_transport_chain", "rows": macro_rows},
        {"schema_version": "execution_v2", "kind": "llm_eto_execution_probes", "fixed_macro_policy": incumbent, "rows": execution_rows},
    )
