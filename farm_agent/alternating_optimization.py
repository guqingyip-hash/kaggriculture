"""Pure state and gate contracts for alternating macro/executor research rounds."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AlternatingStage(str, Enum):
    MACRO_COLLECTION = "macro_collection"
    MACRO_REVIEW = "macro_review"
    EXECUTION_PANEL = "execution_panel"
    EXECUTION_REVIEW = "execution_review"
    REVALIDATION = "revalidation"
    STOPPED = "stopped"


@dataclass(frozen=True)
class RoundEvidence:
    macro_complete: bool
    macro_agent_errors: int
    macro_test_r2: float
    macro_candidate_stable: bool
    execution_complete: bool
    execution_agent_errors: int
    execution_candidate_supported: bool
    net_revalidation_improvement: float | None = None


def next_stage(stage: AlternatingStage, evidence: RoundEvidence, *, minimum_macro_r2: float = 0.15, minimum_net_improvement: float = 0.03) -> AlternatingStage:
    """Apply gates; failures stop rather than silently spending another budget."""
    if stage is AlternatingStage.MACRO_COLLECTION:
        return AlternatingStage.MACRO_REVIEW if evidence.macro_complete and evidence.macro_agent_errors == 0 else AlternatingStage.STOPPED
    if stage is AlternatingStage.MACRO_REVIEW:
        if evidence.macro_test_r2 < minimum_macro_r2 or not evidence.macro_candidate_stable:
            return AlternatingStage.STOPPED
        return AlternatingStage.EXECUTION_PANEL
    if stage is AlternatingStage.EXECUTION_PANEL:
        return AlternatingStage.EXECUTION_REVIEW if evidence.execution_complete and evidence.execution_agent_errors == 0 else AlternatingStage.STOPPED
    if stage is AlternatingStage.EXECUTION_REVIEW:
        return AlternatingStage.REVALIDATION if evidence.execution_candidate_supported else AlternatingStage.STOPPED
    if stage is AlternatingStage.REVALIDATION:
        if evidence.net_revalidation_improvement is None:
            return AlternatingStage.STOPPED
        return AlternatingStage.MACRO_COLLECTION if evidence.net_revalidation_improvement >= minimum_net_improvement else AlternatingStage.STOPPED
    return AlternatingStage.STOPPED
