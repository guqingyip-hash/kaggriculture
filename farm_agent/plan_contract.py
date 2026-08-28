"""Long-horizon plan commitment and daily task-budget compilation.

This module is an experimental boundary between strategic selection and the
existing task executor.  It does not alter production behaviour until an
explicit caller enables it.
"""

from dataclasses import dataclass
from typing import Iterable

from .models import FarmPolicy
from .state import AgentState
from .tasks import generate_tasks


@dataclass(frozen=True)
class DailyTaskBudget:
    """Observable work contract a selected policy should create for one day."""

    day: int
    by_kind: dict[str, int]
    total_tasks: int


@dataclass(frozen=True)
class PlanCommitment:
    """A strategic route with an explicit minimum holding period."""

    name: str
    activated_day: int
    commit_until_day: int
    initial_score: float

    def can_replace(
        self,
        *,
        day: int,
        current_score: float,
        proposed_name: str,
        proposed_score: float,
        minimum_improvement: float,
        emergency: bool = False,
    ) -> bool:
        if proposed_name == self.name:
            return False
        if emergency:
            return True
        if day < self.commit_until_day:
            return False
        return proposed_score >= current_score + minimum_improvement


def compile_daily_task_budget(state: AgentState, policy: FarmPolicy) -> DailyTaskBudget:
    """Compile the present state and policy into task counts for one day."""
    tasks = generate_tasks(
        tiles=state.tiles,
        seeds=state.seeds,
        day=state.day,
        hour=state.hour,
        policy=policy,
        prices=state.market_prices,
    )
    counts: dict[str, int] = {}
    for task in tasks:
        counts[task.kind] = counts.get(task.kind, 0) + 1
    return DailyTaskBudget(
        day=state.day,
        by_kind=dict(sorted(counts.items())),
        total_tasks=len(tasks),
    )


def choose_committed_plan(
    *,
    day: int,
    ranked_plans: Iterable[object],
    active: PlanCommitment | None,
    commitment_days: int,
    minimum_improvement: float,
    emergency: bool = False,
) -> tuple[object, PlanCommitment, bool]:
    """Select a plan while charging a transparent policy-switch threshold.

    ``ranked_plans`` needs only ``name`` and ``total_score`` attributes, which
    keeps this pure helper independent of the candidate-plan implementation.
    """
    plans = list(ranked_plans)
    if not plans:
        raise ValueError("at least one candidate plan is required")
    by_name = {plan.name: plan for plan in plans}
    best = max(plans, key=lambda plan: plan.total_score)
    if active is None or active.name not in by_name:
        commitment = PlanCommitment(
            best.name, day, day + max(1, commitment_days), best.total_score
        )
        return best, commitment, True
    current = by_name[active.name]
    if active.can_replace(
        day=day,
        current_score=current.total_score,
        proposed_name=best.name,
        proposed_score=best.total_score,
        minimum_improvement=minimum_improvement,
        emergency=emergency,
    ):
        commitment = PlanCommitment(
            best.name, day, day + max(1, commitment_days), best.total_score
        )
        return best, commitment, True
    return current, active, False
