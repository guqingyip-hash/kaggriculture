"""Gate mechanism cards into automatic parameter experiments or code review."""

from __future__ import annotations

from dataclasses import asdict

from .execution_genome import E2_EXECUTION_GENOME
from .research_agents import MechanismCard
from .staged_capacity_v5 import StagedCapacityGenomeV5
from .unified_genome_v2 import UnifiedPolicyGenomeV2


MACRO_GENES = set(UnifiedPolicyGenomeV2.__dataclass_fields__) | {
    name for name in StagedCapacityGenomeV5.__dataclass_fields__ if name != "base"
}
EXECUTION_GENES = set(asdict(E2_EXECUTION_GENOME))


def compile_mechanism_experiments(cards: tuple[MechanismCard, ...], *, minimum_relevance: float = 0.55, maximum_risk: float = 0.70) -> dict:
    automatic, code_review, rejected = [], [], []
    for card in cards:
        permitted = MACRO_GENES if card.target_layer == "macro" else EXECUTION_GENES if card.target_layer == "execution" else MACRO_GENES | EXECUTION_GENES
        unknown = sorted(set(card.proposed_genes) - permitted)
        record = {
            "mechanism_id": card.mechanism_id,
            "target_layer": card.target_layer,
            "proposed_genes": list(card.proposed_genes),
            "parameter_values": {key: list(values) for key, values in card.parameter_values.items()},
            "required_controls": list(card.required_controls),
            "expected_observations": list(card.expected_observations),
            "failure_conditions": list(card.failure_conditions),
            "source_ids": list(card.source_ids),
        }
        if card.relevance_score < minimum_relevance or card.transfer_risk > maximum_risk:
            rejected.append({**record, "reason": "relevance_or_transfer_risk_gate"})
        elif card.requires_code_change or unknown:
            code_review.append({**record, "reason": "code_change_gate", "unknown_genes": unknown})
        else:
            automatic.append({**record, "experiment_mode": "bounded_parameter_ablation"})
    return {
        "schema": "mechanism_experiment_manifest_v1",
        "automatic_parameter_experiments": automatic,
        "code_review_required": code_review,
        "rejected": rejected,
    }
