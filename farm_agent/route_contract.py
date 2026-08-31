"""Modelled milestone contracts for evaluating a compiled long-horizon route.

These are explicit expectations derived from a selected policy, not claims
about environment feasibility.  Reports therefore label them *modelled* and
must retain cash/resource blockers separately.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .state import AgentState
from .strategy_compiler import CompiledStrategy


@dataclass(frozen=True)
class AssetSnapshot:
    day: int
    crops: int
    hands: int
    quadrants: int
    geese: int
    cows: int
    sheep: int
    cash: float


@dataclass(frozen=True)
class RouteMilestone:
    name: str
    day: int
    target: AssetSnapshot
    stage_name: str
    confidence: str = "modelled_expectation"


def asset_snapshot(state: AgentState) -> AssetSnapshot:
    crops = geese = cows = sheep = 0
    for row in state.tiles:
        for tile in row:
            if not isinstance(tile, dict):
                continue
            if tile.get("kind") == "PLANT":
                crops += 1
            animal = str(tile.get("animal", ""))
            if animal == "GOOSE":
                geese += 1
            elif animal == "COW":
                cows += 1
            elif animal == "SHEEP":
                sheep += 1
    return AssetSnapshot(
        day=state.day,
        crops=crops,
        hands=max(0, len(state.positions) - 1),
        quadrants=len(state.unlocked_quadrants),
        geese=geese,
        cows=cows,
        sheep=sheep,
        cash=state.money,
    )


def _scaled_target(state_day: int, policy: Any, fraction: float) -> AssetSnapshot:
    animals = {plan.animal: plan.target_count for plan in policy.animals}
    return AssetSnapshot(
        day=state_day,
        crops=round(sum(plan.target_plots for plan in policy.crops) * fraction),
        hands=round(policy.max_hands_per_day * fraction),
        quadrants=max(1, round(policy.land.target_quadrants * fraction)),
        geese=round(animals.get("GOOSE", 0) * fraction),
        cows=round(animals.get("COW", 0) * fraction),
        sheep=round(animals.get("SHEEP", 0) * fraction),
        cash=0.0,
    )


def build_route_contract(strategy: CompiledStrategy) -> tuple[RouteMilestone, ...]:
    """Derive a small, inspectable set of stage-end target ranges.

    Fractions are deliberately conservative; they support a diagnostic gap,
    not a hard assertion that every asset must be affordable on every seed.
    """
    fractions = (0.25, 0.60, 0.90, 0.0)
    milestones = []
    for stage, fraction in zip(strategy.stages, fractions):
        target = _scaled_target(stage.max_day, stage.policy, fraction)
        milestones.append(RouteMilestone(
            name=f"{stage.name}_end",
            day=stage.max_day,
            target=target,
            stage_name=stage.name,
        ))
    return tuple(milestones)


def evaluate_milestone(
    milestone: RouteMilestone, actual: AssetSnapshot,
) -> dict[str, Any]:
    """Compute deficit only for positive targets; cash is observational."""
    target = asdict(milestone.target)
    observed = asdict(actual)
    fields = ("crops", "hands", "quadrants", "geese", "cows", "sheep")
    deficits = {
        field: max(0.0, (target[field] - observed[field]) / max(1, target[field]))
        for field in fields if target[field] > 0
    }
    return {
        "milestone": milestone.name,
        "day": milestone.day,
        "stage_name": milestone.stage_name,
        "confidence": milestone.confidence,
        "target": target,
        "actual": observed,
        "deficits": deficits,
        "modelled_realization_gap": round(sum(deficits.values()) / len(deficits), 4) if deficits else 0.0,
    }
