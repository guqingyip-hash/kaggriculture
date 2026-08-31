"""Compile one V2 economic genome into an explicit, committed macro route.

This is the bridge between high-level strategy parameters and the task/action
executor.  It is deliberately deterministic: EA searches the genome offline;
an episode executes one compiled route instead of switching strategy arms on
short-term observations.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .economy_model import town_demand_per_day
from .models import AnimalPlan, FarmPolicy, LandPlan, SellingPlan
from .state import AgentState
from .unified_genome_v2 import UnifiedPolicyGenomeV2, unified_policy_v2


COMPILER_VERSION = "compiler_v2_phase_controller"


@dataclass(frozen=True)
class PhaseController:
    """State-gated, monotone controller for one committed macro route.

    The V2 genome already contains the investment timing and reserve fields.
    This controller turns those fields into a continuous route: capital is not
    released merely because a calendar day arrived, and a route that has begun
    capital setup never falls back to bootstrap after a temporary cash dip.
    """

    capital_open_day: int
    compound_start_day: int
    liquidation_day: int
    capital_cash_gate: int
    requires_capital: bool
    cash_to_hire_threshold: int = 0
    cash_to_land_threshold: int = 0
    livestock_expansion_condition: int = 0
    market_hold_condition: float = 0.0
    town_demand_switch_threshold: int = 0
    workload_per_hand_limit: int = 0

    def stage_index(self, state: AgentState, *, prior_stage_index: int = 0) -> int:
        if state.day >= self.liquidation_day:
            return 3
        if prior_stage_index >= 2:
            return 2
        if prior_stage_index >= 1:
            return 2 if state.day >= self.compound_start_day else 1
        if state.day < self.capital_open_day:
            return 0
        if self.requires_capital and state.money < self.capital_cash_gate:
            return 0
        return 2 if state.day >= self.compound_start_day else 1

    def apply_policy(self, policy: FarmPolicy, *, state: AgentState, stage_index: int) -> FarmPolicy:
        """Translate phase genes into real policy controls for this state."""
        result = policy
        if stage_index < 3:
            if self.cash_to_hire_threshold:
                result = replace(
                    result,
                    minimum_cash_after_hire=max(
                        result.minimum_cash_after_hire,
                        self.cash_to_hire_threshold,
                    ),
                )
            if self.cash_to_land_threshold:
                result = replace(
                    result,
                    land=replace(
                        result.land,
                        minimum_cash_after_purchase=max(
                            result.land.minimum_cash_after_purchase,
                            self.cash_to_land_threshold,
                        ),
                    ),
                )
            if self.livestock_expansion_condition:
                result = replace(
                    result,
                    animals=tuple(
                        replace(
                            plan,
                            minimum_cash_after_purchase=max(
                                plan.minimum_cash_after_purchase,
                                self.livestock_expansion_condition,
                            ),
                        )
                        for plan in result.animals
                    ),
                )
            if self.market_hold_condition:
                ratios = tuple(
                    (product, max(ratio, self.market_hold_condition))
                    for product, ratio in result.selling.product_minimum_price_ratios
                )
                result = replace(
                    result,
                    selling=replace(
                        result.selling,
                        minimum_price_ratio=max(
                            result.selling.minimum_price_ratio,
                            self.market_hold_condition,
                        ),
                        product_minimum_price_ratios=ratios,
                    ),
                )
            if self.workload_per_hand_limit:
                result = replace(
                    result,
                    workload_based_hiring=True,
                    productive_hours_per_unit=self.workload_per_hand_limit,
                )
        if self.town_demand_switch_threshold:
            demand = town_demand_per_day(state.unlocked_shops)
            if max(demand.values(), default=0) >= self.town_demand_switch_threshold:
                result = replace(result, dynamic_crop_ranking=True)
        return result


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
    controller: PhaseController | None = None

    def decide(self, state: AgentState, *, prior_stage_index: int = 0) -> CompiledStage:
        if self.controller is None:
            matches = [stage for stage in self.stages if stage.accepts(state)]
            if not matches:
                raise ValueError(f"compiled strategy {self.name!r} has no stage for day {state.day}")
            return matches[-1]
        index = self.controller.stage_index(state, prior_stage_index=prior_stage_index)
        try:
            stage = self.stages[index]
        except IndexError as exc:
            raise ValueError(f"compiled strategy {self.name!r} has no phase index {index}") from exc
        policy = self.controller.apply_policy(stage.policy, state=state, stage_index=index)
        return stage if policy is stage.policy else replace(stage, policy=policy)

    def phase_index(self, stage: CompiledStage) -> int:
        """Resolve a contextualized stage without relying on object identity."""
        for index, candidate in enumerate(self.stages):
            if candidate.name == stage.name:
                return index
        raise ValueError(f"stage {stage.name!r} is not part of {self.name!r}")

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
    recovery_day = (
        min(29, max(4, 30 - genome.endgame_horizon))
        if genome.endgame_horizon
        else min(29, max(4, genome.liquidate_day))
    )
    bootstrap_end = min(recovery_day - 3, max(2, animal_start - 1))
    setup_start = bootstrap_end + 1
    land_start = min(29, max(0, genome.land_purchase_start_day))
    land_end = min(26, max(land_start, genome.land_purchase_last_day))
    investment_open_days = [animal_start] if any(
        (genome.target_geese, genome.target_cows, genome.target_sheep)
    ) else []
    if genome.target_quadrants > 1:
        investment_open_days.append(land_start)
    capital_open_day = max(setup_start, min(investment_open_days, default=setup_start))
    investment_end_days = [animal_end] if any(
        (genome.target_geese, genome.target_cows, genome.target_sheep)
    ) else []
    if genome.target_quadrants > 1:
        investment_end_days.append(land_end)
    setup_end = min(recovery_day - 2, max(setup_start, max(investment_end_days, default=setup_start)))
    requires_capital = bool(investment_open_days)
    cash_gate = max(
        genome.operating_cash_reserve,
        genome.animal_min_cash_after_purchase if any(
            (genome.target_geese, genome.target_cows, genome.target_sheep)
        ) else 0,
        genome.minimum_cash_after_land if genome.target_quadrants > 1 else 0,
        genome.livestock_expansion_condition if any(
            (genome.target_geese, genome.target_cows, genome.target_sheep)
        ) else 0,
        genome.cash_to_land_threshold if genome.target_quadrants > 1 else 0,
    )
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
        controller=PhaseController(
            capital_open_day=capital_open_day,
            compound_start_day=setup_end + 1,
            liquidation_day=recovery_day,
            capital_cash_gate=cash_gate,
            requires_capital=requires_capital,
            cash_to_hire_threshold=genome.cash_to_hire_threshold,
            cash_to_land_threshold=genome.cash_to_land_threshold,
            livestock_expansion_condition=genome.livestock_expansion_condition,
            market_hold_condition=genome.market_hold_condition,
            town_demand_switch_threshold=genome.town_demand_switch_threshold,
            workload_per_hand_limit=genome.workload_per_hand_limit,
        ),
    )
