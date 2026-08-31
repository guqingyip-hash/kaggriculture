"""Orchestrate SourceScoutAgent -> MechanismExtractorAgent -> ETO gates."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from .mechanism_transfer import compile_mechanism_experiments
from .research_agents import MechanismExtractorAgent, MechanismCard, SourceScoutAgent, _card_from_dict


@dataclass(frozen=True)
class DualAgentArtifacts:
    sources: Path
    mechanisms: Path
    experiments: Path
    decision: Path


class DualAgentResearchLoop:
    """One bounded reflection cycle; rollout execution remains gate-controlled."""

    def __init__(self, scout: SourceScoutAgent, extractor: MechanismExtractorAgent) -> None:
        self.scout = scout
        self.extractor = extractor

    def run(self, *, research_state: dict[str, Any], output_dir: Path) -> DualAgentArtifacts:
        output_dir.mkdir(parents=True, exist_ok=True)
        source_artifact = self.scout.run(research_state)
        mechanism_artifact = self.extractor.run(source_artifact, research_state)
        cards = tuple(_card_from_dict(row) for row in mechanism_artifact["mechanism_cards"])
        experiment_manifest = compile_mechanism_experiments(cards)
        sources_path = output_dir / "sources.json"
        mechanisms_path = output_dir / "mechanisms.json"
        experiments_path = output_dir / "experiment_manifest.json"
        decision_path = output_dir / "decision.json"
        sources_path.write_text(json.dumps(source_artifact, indent=2, ensure_ascii=False), encoding="utf-8")
        mechanisms_path.write_text(json.dumps(mechanism_artifact, indent=2, ensure_ascii=False), encoding="utf-8")
        experiments_path.write_text(json.dumps(experiment_manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        automatic = len(experiment_manifest["automatic_parameter_experiments"])
        code_review = len(experiment_manifest["code_review_required"])
        decision = {
            "schema": "dual_agent_research_decision_v1",
            "automatic_parameter_experiments": automatic,
            "code_review_required": code_review,
            "rejected": len(experiment_manifest["rejected"]),
            "next_state": "ready_for_bounded_experiment_generation" if automatic else "await_code_review_or_new_sources",
            "guardrails": [
                "External mechanisms are hypotheses, not target-domain evidence.",
                "Only existing versioned genes may enter automatic parameter experiments.",
                "New code or execution plugins require review and a contract smoke.",
                "No source code or fixed action table is copied into the submission agent.",
            ],
        }
        decision_path.write_text(json.dumps(decision, indent=2), encoding="utf-8")
        return DualAgentArtifacts(sources_path, mechanisms_path, experiments_path, decision_path)
