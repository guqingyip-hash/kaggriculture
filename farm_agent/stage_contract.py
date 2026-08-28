"""Explicit, testable macro routes for capital-compounding experiments.

These contracts sit above the unit task scheduler.  They do not prescribe
individual moves; they decide the current funding/production regime from
calendar, cash and land state.  Keeping this boundary explicit makes an EA
search over route thresholds meaningful and prevents it from mutating 720
opaque atomic actions.
"""

from dataclasses import dataclass
from typing import Iterable

from .capital_controller import (
    BOOTSTRAP_POLICY,
    COMPOUND_POLICY,
    EXPAND_POLICY,
    FIRST_PAYOUT_POLICY,
    REINVEST_POLICY,
    CapitalPhase,
)
from .livestock_search import LivestockGenome, livestock_policy
from .models import FarmPolicy, LandPlan, SellingPlan
from .state import AgentState


@dataclass(frozen=True)
class RouteStage:
    name: str
    phase: CapitalPhase
    policy: FarmPolicy
    min_day: int = 0
    max_day: int = 29
    min_money: float = 0.0
    min_quadrants: int = 1

    def accepts(self, state: AgentState) -> bool:
        return (
            self.min_day <= state.day <= self.max_day
            and state.money >= self.min_money
            and len(state.unlocked_quadrants) >= self.min_quadrants
        )


@dataclass(frozen=True)
class RouteDecision:
    route: str
    stage: RouteStage
    reason: str


@dataclass(frozen=True)
class RouteContract:
    """Ordered fall-through macro route with an explicit liquidation stage."""

    name: str
    stages: tuple[RouteStage, ...]

    def decide(self, state: AgentState) -> RouteDecision:
        matches = [stage for stage in self.stages if stage.accepts(state)]
        if not matches:
            raise ValueError(f"route {self.name!r} has no legal stage for day {state.day}")
        # Later stages win so a funded expansion is not shadowed by bootstrap.
        stage = matches[-1]
        return RouteDecision(
            self.name, stage,
            f"{stage.name}: day={state.day}, cash={state.money:.0f}, "
            f"quadrants={len(state.unlocked_quadrants)}",
        )


def _liquidation(policy: FarmPolicy) -> FarmPolicy:
    return FarmPolicy(
        **{**policy.__dict__,
           "max_hands_per_day": min(6, policy.max_hands_per_day),
           "last_hiring_day": 26,
           "selling": SellingPlan(0.0, 27, 1, impact_sorted=True),
           "land": LandPlan(target_quadrants=1)}
    )


def cashflow_crop_route() -> RouteContract:
    """Conservative crop-first route; the reference capital-loop contract."""
    return RouteContract("cashflow_crop", (
        RouteStage("bootstrap", CapitalPhase.BOOTSTRAP, BOOTSTRAP_POLICY, max_day=2),
        RouteStage("first_payout", CapitalPhase.FIRST_PAYOUT, FIRST_PAYOUT_POLICY, min_day=3, max_day=5),
        RouteStage("reinvest", CapitalPhase.REINVEST, REINVEST_POLICY, min_day=6, max_day=26),
        RouteStage("expand", CapitalPhase.EXPAND, EXPAND_POLICY, min_day=9, max_day=26, min_money=6000),
        RouteStage("compound", CapitalPhase.COMPOUND, COMPOUND_POLICY, min_day=14, max_day=26, min_money=10000, min_quadrants=2),
        RouteStage("liquidate", CapitalPhase.LIQUIDATE, _liquidation(COMPOUND_POLICY), min_day=27),
    ))


def global_task_livestock_route(
    genome: LivestockGenome | None = None,
) -> RouteContract:
    """Cash-gated animal route seeded from the proven global-task branch.

    The livestock policy is deliberately inaccessible until day 10 and a
    cash/land gate are both met.  It is an experimental route, not a claim
    that the analytic livestock annuity score is calibrated.
    """
    genome = genome or LivestockGenome(4, 4, 9, 9, 800, 3, 4, 10, 8, 3)
    animal_policy = livestock_policy(genome)
    return RouteContract("global_task_livestock", (
        RouteStage("bootstrap", CapitalPhase.BOOTSTRAP, BOOTSTRAP_POLICY, max_day=2),
        RouteStage("first_payout", CapitalPhase.FIRST_PAYOUT, FIRST_PAYOUT_POLICY, min_day=3, max_day=5),
        RouteStage("reinvest", CapitalPhase.REINVEST, REINVEST_POLICY, min_day=6, max_day=26),
        RouteStage("expand", CapitalPhase.EXPAND, EXPAND_POLICY, min_day=9, max_day=26, min_money=6000),
        RouteStage("animal_compound", CapitalPhase.COMPOUND, animal_policy, min_day=10, max_day=26, min_money=8500, min_quadrants=2),
        RouteStage("liquidate", CapitalPhase.LIQUIDATE, _liquidation(animal_policy), min_day=27),
    ))


def available_routes() -> tuple[RouteContract, ...]:
    """Named, intentionally small route set for matched route experiments."""
    return (cashflow_crop_route(), global_task_livestock_route())


def route_by_name(name: str, routes: Iterable[RouteContract] | None = None) -> RouteContract:
    for route in routes or available_routes():
        if route.name == name:
            return route
    raise ValueError(f"unknown route {name!r}")
