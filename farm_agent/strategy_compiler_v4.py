"""Compile MacroGenomeV4 into a monotone, state-gated five-stage program."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .economy_model import CROP_ECONOMICS
from .macro_genome_v4 import (
    ANIMALS, CROPS, PRODUCTS, MacroGenomeV4, RouteGenome, StageGene,
    evaluate_rule, public_features, repair_macro_genome_v4,
)
from .models import AnimalPlan, CropPlan, ExecutionOptions, FarmPolicy, FertilizerPlan, LandPlan, SellingPlan
from .state import AgentState
from .unified_genome_v2 import SEED_PRICES


COMPILER_V4_VERSION = "compiler_v4_bounded_program_v1"


@dataclass
class StrategyMemoryV4:
    active_route_index: int = 0
    active_stage_index: int = 0
    stage_entered_step: int = 0
    route_candidate: int | None = None
    route_candidate_since: int = 0
    failed_stage: bool = False

    def reset(self) -> None:
        self.active_route_index = 0
        self.active_stage_index = 0
        self.stage_entered_step = 0
        self.route_candidate = None
        self.route_candidate_since = 0
        self.failed_stage = False


@dataclass(frozen=True)
class StageContractV4:
    route_index: int
    stage_index: int
    name: str
    policy: FarmPolicy
    intent: str
    completion: str
    allowed_task_kinds: tuple[str, ...]
    forbidden_task_kinds: tuple[str, ...]
    budget: dict[str, int]
    targets: dict[str, Any]


@dataclass(frozen=True)
class CompiledStrategyV4:
    genome: MacroGenomeV4
    executor_id: str = "E_v4_stateful_chains"
    routes: tuple[tuple[StageContractV4, ...], ...] = field(default_factory=tuple)

    @property
    def active_stage(self) -> str:
        return self.routes[0][0].name

    @property
    def active_route(self) -> str:
        return self.genome.routes[0].route_id

    def _select_route(self, features: dict[str, Any], memory: StrategyMemoryV4, step: int) -> int:
        gate = self.genome.route_gate
        desired = 0
        if gate.enabled:
            for rule, route_index in zip(gate.rules, gate.route_indices):
                if evaluate_rule(rule, features):
                    desired = route_index
                    break
        if desired == memory.active_route_index:
            memory.route_candidate = None
            return desired
        if memory.route_candidate != desired:
            memory.route_candidate = desired
            memory.route_candidate_since = step
            return memory.active_route_index
        if step - memory.route_candidate_since >= gate.hysteresis_hours:
            memory.active_route_index = desired
            memory.active_stage_index = 0
            memory.stage_entered_step = step
            memory.route_candidate = None
        return memory.active_route_index

    def decide(
        self, state: AgentState, memory: StrategyMemoryV4,
        *, opponent: dict[str, Any] | None = None,
    ) -> StageContractV4:
        step = state.day * 24 + state.hour
        features = public_features(state, opponent=opponent)
        route_index = self._select_route(features, memory, step)
        route = self.genome.routes[route_index]
        stages = self.routes[route_index]
        index = min(memory.active_stage_index, len(stages) - 1)
        gene = route.stages[index]

        if memory.failed_stage and index > 0:
            fallback = min(index, gene.fallback_stage)
            memory.active_stage_index = fallback
            memory.stage_entered_step = step
            memory.failed_stage = False
            return stages[fallback]

        committed = step - memory.stage_entered_step < gene.minimum_commitment_hours
        should_exit = state.day > gene.maximum_day or evaluate_rule(gene.exit_rule, features)
        if not committed and should_exit and index < len(stages) - 1:
            candidate = index + 1
            while candidate < len(stages) - 1 and not route.stages[candidate].enabled:
                candidate += 1
            next_gene = route.stages[candidate]
            if state.day >= next_gene.minimum_day and evaluate_rule(next_gene.entry_rule, features):
                memory.active_stage_index = candidate
                memory.stage_entered_step = step
                index = candidate
        return stages[index]

    def phase_index(self, stage: StageContractV4) -> int:
        return stage.stage_index

    def describe(self) -> tuple[str, ...]:
        return tuple(
            f"Route {route_index} / stage {stage.stage_index} {stage.name}: "
            f"{stage.intent} Completion: {stage.completion}"
            for route_index, route in enumerate(self.routes)
            for stage in route
        )


def _policy(stage: StageGene, stage_index: int) -> FarmPolicy:
    crops = []
    for crop, target in zip(CROPS, stage.crop_targets):
        if target <= 0:
            continue
        facts = CROP_ECONOMICS[crop]
        crops.append(CropPlan(crop, target, SEED_PRICES[crop], facts.max_yield_day, stage.maximum_day))
    animals = tuple(
        AnimalPlan(
            animal=animal, structure=structure, target_count=target,
            earliest_purchase_day=(30 if stage_index == 4 else stage.minimum_day),
            last_purchase_day=(0 if stage_index == 4 else stage.maximum_day),
            max_daily_purchase=max(1, min(12, target)),
            minimum_cash_after_purchase=stage.cash_reserve,
            feed_reserve_days=stage.feed_reserve_days,
            buy_feed=animal in {"COW", "SHEEP"},
        )
        for (animal, structure, _field), target in zip(ANIMALS, stage.animal_targets)
        if target > 0 and stage_index not in {0, 1}
    )
    ratios = tuple(zip(PRODUCTS, stage.minimum_price_ratios))
    global_ratio = 0.0 if stage.selling_mode in {"immediate", "liquidate"} else min(stage.minimum_price_ratios)
    return FarmPolicy(
        crops=tuple(crops), max_hands_per_day=stage.hire_daily_limit,
        minimum_cash_after_hire=stage.cash_reserve,
        last_hiring_day=stage.maximum_day,
        selling=SellingPlan(
            minimum_price_ratio=global_ratio,
            liquidate_from_day=stage.minimum_day if stage.selling_mode == "liquidate" else 29,
            shed_pressure_limit=1 if stage.selling_mode == "liquidate" else stage.shed_pressure_limit,
            impact_sorted=True,
            product_minimum_price_ratios=ratios,
        ),
        fertilizer=FertilizerPlan(
            enabled=stage.fertilizer_target_stock > 0,
            target_crops=tuple(crop for crop, target in zip(CROPS, stage.crop_targets) if target > 0),
            max_stock=stage.fertilizer_target_stock,
            maximum_buy_price=500,
        ),
        animals=animals,
        land=LandPlan(
            target_quadrants=stage.land_target,
            minimum_cash_after_purchase=stage.cash_reserve,
            earliest_purchase_day=stage.minimum_day,
            last_purchase_day=stage.maximum_day,
            seed_budget_after_purchase=min(stage.land_purchase_budget, 4000),
            maximum_purchase_budget=stage.land_purchase_budget,
        ),
        operating_cash_reserve=stage.cash_reserve,
        quadrant_scheduling=True,
        dynamic_crop_ranking=True,
        workload_based_hiring=True,
        productive_hours_per_unit=20,
        global_task_scheduling=True,
        execution=ExecutionOptions(transport_value_threshold=stage.transport_trigger),
        target_hands=stage.hire_target,
    )


def _contract(route_index: int, stage_index: int, gene: StageGene) -> StageContractV4:
    allowed = {
        0: ("PLANT", "WATER", "HARVEST", "DELIVER_TO_SHED", "DIG"),
        1: ("PLANT", "WATER", "HARVEST", "DELIVER_TO_SHED", "DIG", "BUILD_STRUCTURE"),
        2: ("PLANT", "WATER", "HARVEST", "DIG", "BUILD_STRUCTURE", "PICKUP_ANIMAL", "PLACE_ANIMAL", "PICKUP_FEED", "FEED", "CARE", "ANIMAL_HARVEST", "DELIVER_TO_SHED"),
        3: ("PLANT", "WATER", "HARVEST", "BUILD_STRUCTURE", "PICKUP_ANIMAL", "PLACE_ANIMAL", "PICKUP_FEED", "FEED", "CARE", "ANIMAL_HARVEST", "COLLECT_FERTILIZER", "PICKUP_FERTILIZER", "FERTILIZE", "DELIVER_TO_SHED", "DIG"),
        4: ("HARVEST", "ANIMAL_HARVEST", "COLLECT_FERTILIZER", "DELIVER_TO_SHED", "DIG"),
    }[stage_index]
    all_kinds = set().union(*({
        "PLANT", "WATER", "HARVEST", "DELIVER_TO_SHED", "DIG", "BUILD_STRUCTURE",
        "PICKUP_ANIMAL", "PLACE_ANIMAL", "PICKUP_FEED", "FEED", "CARE",
        "ANIMAL_HARVEST", "COLLECT_FERTILIZER", "PICKUP_FERTILIZER", "FERTILIZE",
    },))
    return StageContractV4(
        route_index, stage_index, gene.name, _policy(gene, stage_index),
        intent=f"Maintain stage targets from day {gene.minimum_day} to {gene.maximum_day} with cash reserve {gene.cash_reserve}.",
        completion=f"Exit rule or maximum day {gene.maximum_day}, after {gene.minimum_commitment_hours} committed hours.",
        allowed_task_kinds=allowed,
        forbidden_task_kinds=tuple(sorted(all_kinds - set(allowed))),
        budget={"cash_reserve": gene.cash_reserve, "land_purchase_budget": gene.land_purchase_budget},
        targets={
            "hands": gene.hire_target, "land": gene.land_target,
            "crops": dict(zip(CROPS, gene.crop_targets)),
            "animals": {animal: target for (animal, _structure, _field), target in zip(ANIMALS, gene.animal_targets)},
        },
    )


def compile_strategy_v4(genome: MacroGenomeV4) -> CompiledStrategyV4:
    genome = repair_macro_genome_v4(genome)
    routes = tuple(
        tuple(_contract(route_index, stage_index, stage) for stage_index, stage in enumerate(route.stages))
        for route_index, route in enumerate(genome.routes)
    )
    return CompiledStrategyV4(genome=genome, routes=routes)
