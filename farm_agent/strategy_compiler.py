"""Compile one V2 economic genome into an explicit, committed macro route.

This is the bridge between high-level strategy parameters and the task/action
executor.  It is deliberately deterministic: EA searches the genome offline;
an episode executes one compiled route instead of switching strategy arms on
short-term observations.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .models import AnimalPlan, FarmPolicy, LandPlan, SellingPlan
from .state import AgentState
from .unified_genome_v2 import UnifiedPolicyGenomeV2, unified_policy_v2


@dataclass(frozen=True)
class CompiledStage:
    name: str
    min_day: int
    max_day: int
    policy: FarmPolicy
    intent: str
    completion: str

    def accepts(self, state: AgentState) -> bool:
        return self.min_day <= state.day <= self.max_day


@dataclass(frozen=True)
class CompiledStrategy:
    """One complete 30-day route with readable intent and fixed stage order."""

    name: str
    executor_id: str
    stages: tuple[CompiledStage, ...]

    def decide(self, state: AgentState) -> CompiledStage:
        matches = [stage for stage in self.stages if stage.accepts(state)]
        if not matches:
            raise ValueError(f"compiled strategy {self.name!r} has no stage for day {state.day}")
        return matches[-1]

    def describe(self) -> tuple[str, ...]:
        return tuple(
            f"Day {stage.min_day}-{stage.max_day}: {stage.name}. "
            f"Intent: {stage.intent}. Completion: {stage.completion}."
            for stage in self.stages
        )


def _disable_animal_investment(policy: FarmPolicy) -> FarmPolicy:
    return replace(policy, animals=(), animal=AnimalPlan(target_count=0), land=replace(policy.land, target_quadrants=1))


def _recovery_policy(policy: FarmPolicy) -> FarmPolicy:
    # Endgame preserves field execution but removes incentives for further
    # capital expansion and makes all stored products sale-eligible.
    return replace(
        policy,
        max_hands_per_day=min(policy.max_hands_per_day, 8),
        last_hiring_day=min(policy.last_hiring_day, 26),
        selling=SellingPlan(
            minimum_price_ratio=0.0,
            liquidate_from_day=policy.selling.liquidate_from_day,
            shed_pressure_limit=1,
            impact_sorted=True,
        ),
        land=LandPlan(target_quadrants=1),
        animals=tuple(
            replace(plan, last_purchase_day=min(plan.last_purchase_day, 0))
            for plan in policy.animals
        ),
    )


def compile_strategy(genome: UnifiedPolicyGenomeV2, *, executor_id: str = "E2_transport_chain") -> CompiledStrategy:
    """Translate a high-level V2 genome into one committed human-readable route."""
    base = unified_policy_v2(genome)
    animal_start = min(25, max(0, genome.animal_purchase_start_day))
    animal_end = min(26, max(animal_start, genome.animal_purchase_last_day))
    # Leave every route at least one day for bootstrap, setup, production and
    # recovery even when an exploratory genome proposes a pathological early
    # liquidation day.
    recovery_day = min(29, max(4, genome.liquidate_day))
    bootstrap_end = min(recovery_day - 3, max(2, animal_start - 1))
    setup_start = bootstrap_end + 1
    setup_end = min(recovery_day - 2, max(setup_start, animal_end))
    stages = (
        CompiledStage(
            "bootstrap_cashflow", 0, bootstrap_end, _disable_animal_investment(base),
            "Build cashflow with crops; protect land and livestock capital.",
            "Reach the configured livestock/expansion opening day without premature animal purchases.",
        ),
        CompiledStage(
            "capital_setup", setup_start, setup_end, base,
            "Execute the configured land purchase and staged livestock investment rules.",
            "Animal purchase window closes or the configured capital milestones have been attempted.",
        ),
        CompiledStage(
            "compound_production", setup_end + 1, recovery_day - 1, base,
            "Maintain crops, animals, feed, fertilizer and transport as one production system.",
            "Reach the recovery window while preserving production assets.",
        ),
        CompiledStage(
            "recovery_and_liquidation", recovery_day, 29, _recovery_policy(base),
            "Stop new capital commitments and convert inventory into terminal cash.",
            "End of the 30-day episode.",
        ),
    )
    return CompiledStrategy(
        name=f"compiled_v2_{genome.executor_profile}",
        executor_id=executor_id,
        stages=stages,
    )
