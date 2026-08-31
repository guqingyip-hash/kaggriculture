"""Pure contracts for execution-layer proposals, metrics, and root-cause gates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class ExecutionMetrics:
    mean_score: float
    worst_seed_score: float
    score_stddev: float
    delta_vs_e2: float
    agent_error_turns: int
    effective_task_completion_rate: float
    avoidable_pass_hours: int
    travel_hours: int
    deadline_misses: int
    reservation_conflicts: int
    stranded_inventory_value: float
    action_chain_completion_rate: float
    plan_realization_gap: float

    @property
    def risk_adjusted_score(self) -> float:
        return self.mean_score - self.score_stddev


Branch = Literal["macro", "execution", "repair_execution_first", "joint_ready"]


def execution_gap_gate(
    metrics: ExecutionMetrics,
    *,
    expected_macro_score: float | None = None,
    realization_gap_limit: float = 0.15,
    completion_floor: float = 0.75,
) -> Branch:
    """Route research by evidence; joint search is not enabled by default."""
    execution_bad = (
        metrics.agent_error_turns > 0
        or metrics.plan_realization_gap > realization_gap_limit
        or metrics.effective_task_completion_rate < completion_floor
        or metrics.deadline_misses > 0
    )
    macro_bad = (
        expected_macro_score is not None
        and metrics.mean_score < 0.85 * expected_macro_score
    )
    if execution_bad and macro_bad:
        return "repair_execution_first"
    if execution_bad:
        return "execution"
    return "macro"


@dataclass(frozen=True)
class ExecutionProposal:
    proposal_id: str
    observed_problem: str
    proposed_execution_genes: tuple[str, ...]
    expected_trace_change: tuple[str, ...]
    required_controls: tuple[str, ...]
    failure_conditions: tuple[str, ...]


def validate_execution_proposal(
    proposal: ExecutionProposal,
    *,
    legal_genes: set[str],
    rejected_mechanisms: set[str] | None = None,
) -> None:
    if not proposal.proposal_id.strip() or not proposal.observed_problem.strip():
        raise ValueError("proposal needs an id and an observed problem")
    unknown = set(proposal.proposed_execution_genes) - legal_genes
    if unknown:
        raise ValueError(f"proposal references unknown execution genes: {sorted(unknown)}")
    if "E2 baseline" not in proposal.required_controls:
        raise ValueError("proposal must include the E2 baseline control")
    if not proposal.expected_trace_change or not proposal.failure_conditions:
        raise ValueError("proposal needs trace predictions and failure conditions")
    if rejected_mechanisms and proposal.proposal_id in rejected_mechanisms:
        raise ValueError("proposal repeats a mechanism in negative-transfer memory")
