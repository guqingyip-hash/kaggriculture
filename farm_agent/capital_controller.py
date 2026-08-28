"""Stage-gated capital allocation for experimental Kaggriculture agents.

The controller deliberately separates *when* the farm may spend from the
execution layer that decides how workers move.  A policy can therefore remain
small and cash-safe during the opening instead of asking the market layer to
buy seeds, land, animals, and daily labour all at once.
"""

from dataclasses import dataclass, replace
from enum import Enum

from .memory import EpisodeMemory
from .models import (
    DEADLINE_RESERVATION_EXECUTION,
    CropPlan,
    FarmPolicy,
    LandPlan,
    SellingPlan,
)
from .state import AgentState


class CapitalPhase(str, Enum):
    """The seven economic phases in their intended order."""

    BOOTSTRAP = "bootstrap_cashflow"
    FIRST_PAYOUT = "first_payout"
    REINVEST = "reinvest_daily_labour"
    EXPAND = "cash_gated_expansion"
    COMPOUND = "crop_animal_compound"
    ADAPT = "town_opponent_adaptation"
    LIQUIDATE = "endgame_liquidation"


@dataclass(frozen=True)
class CapitalDecision:
    phase: CapitalPhase
    policy: FarmPolicy
    observed_daily_cash_delta: float
    reason: str


def _crop(crop: str, plots: int, seed_price: int, harvest_days: int) -> CropPlan:
    return CropPlan(
        crop=crop,
        target_plots=plots,
        seed_price=seed_price,
        harvest_age_days=harvest_days,
        last_planting_day=max(0, 29 - harvest_days),
    )


def _observed_daily_cash_delta(state: AgentState, memory: EpisodeMemory) -> float:
    """Return a conservative observed change, never an imagined profit."""
    yesterday = memory.daily_money.get(state.day - 1)
    if yesterday is None:
        return 0.0
    return state.money - yesterday


def _policy(
    *,
    crops: tuple[CropPlan, ...],
    hands: int,
    reserve: int,
    quadrants: int = 1,
    land_day: int = 30,
    selling_day: int = 27,
    dynamic: bool = False,
) -> FarmPolicy:
    return FarmPolicy(
        crops=crops,
        max_hands_per_day=hands,
        # Hiring decisions use this floor one worker at a time.  It keeps a
        # day-one seed purchase from consuming the funds needed tomorrow.
        minimum_cash_after_hire=reserve,
        last_hiring_day=28,
        selling=SellingPlan(0.0, selling_day, 80, impact_sorted=True),
        land=LandPlan(
            target_quadrants=quadrants,
            minimum_cash_after_purchase=reserve,
            earliest_purchase_day=land_day,
            last_purchase_day=18,
            minimum_productive_occupancy=0.12 if quadrants > 1 else 0.0,
            seed_budget_after_purchase=500 if quadrants > 1 else 0,
        ),
        operating_cash_reserve=reserve,
        dynamic_crop_ranking=dynamic,
        global_task_scheduling=True,
        execution=DEADLINE_RESERVATION_EXECUTION,
    )


BOOTSTRAP_POLICY = _policy(
    crops=(_crop("WHEAT", 6, 10, 4), _crop("CARROT", 4, 20, 3)),
    hands=4,
    reserve=450,
)

FIRST_PAYOUT_POLICY = _policy(
    crops=(_crop("WHEAT", 8, 10, 4), _crop("CARROT", 6, 20, 3)),
    hands=5,
    reserve=650,
)

REINVEST_POLICY = _policy(
    crops=(
        _crop("WHEAT", 10, 10, 4),
        _crop("CARROT", 8, 20, 3),
        _crop("TOMATO", 4, 50, 8),
    ),
    hands=6,
    reserve=1000,
)

EXPAND_POLICY = _policy(
    crops=(
        _crop("WHEAT", 10, 10, 4),
        _crop("CARROT", 10, 20, 3),
        _crop("TOMATO", 8, 50, 8),
        _crop("MELON", 4, 80, 12),
    ),
    hands=7,
    reserve=1800,
    quadrants=2,
    land_day=9,
    dynamic=True,
)

COMPOUND_POLICY = _policy(
    crops=(
        _crop("WHEAT", 12, 10, 4),
        _crop("CARROT", 10, 20, 3),
        _crop("TOMATO", 10, 50, 8),
        _crop("MELON", 8, 80, 12),
    ),
    hands=8,
    reserve=2600,
    quadrants=3,
    land_day=14,
    dynamic=True,
)


def decide_capital_phase(
    state: AgentState, memory: EpisodeMemory,
) -> CapitalDecision:
    """Choose a spend regime from real cash, calendar, and farm progress.

    This first version intentionally makes phase 5 a crop-led compound phase.
    Animals are not enabled merely because the calendar advances: the current
    animal task executor has not yet demonstrated useful work rates.  That is
    a safety gate, not a claim that the full animal phase is solved.
    """
    delta = _observed_daily_cash_delta(state, memory)
    quadrants = len(state.unlocked_quadrants)

    if state.day >= 27:
        return CapitalDecision(
            CapitalPhase.LIQUIDATE,
            replace(
                COMPOUND_POLICY,
                max_hands_per_day=6,
                last_hiring_day=26,
                selling=SellingPlan(0.0, 27, 1, impact_sorted=True),
                land=LandPlan(target_quadrants=quadrants),
            ),
            delta,
            "endgame: stop new capital commitments and liquidate inventory",
        )

    if state.day <= 2:
        return CapitalDecision(
            CapitalPhase.BOOTSTRAP,
            BOOTSTRAP_POLICY,
            delta,
            "opening: short-cycle crops plus a protected daily-hire reserve",
        )

    # Before a confirmed cash event, retain the short-cycle portfolio.  The
    # day gate avoids getting stuck when a harvest is delayed by routing.
    if state.day <= 5 and state.money < 3600 and delta <= 250:
        return CapitalDecision(
            CapitalPhase.FIRST_PAYOUT,
            FIRST_PAYOUT_POLICY,
            delta,
            "awaiting first realised cash: do not buy land or animals yet",
        )

    if quadrants == 1 and state.day >= 9 and state.money >= 6000:
        return CapitalDecision(
            CapitalPhase.EXPAND,
            EXPAND_POLICY,
            delta,
            "cash gate passed: one extra quadrant can be bought with seed and labour reserve intact",
        )

    if quadrants >= 3 and state.day >= 18:
        return CapitalDecision(
            CapitalPhase.ADAPT,
            replace(COMPOUND_POLICY, dynamic_crop_ranking=True),
            delta,
            "late game: retain a Town/opponent-ready adaptive crop policy",
        )

    if quadrants >= 2 and state.day >= 14 and state.money >= 10000:
        return CapitalDecision(
            CapitalPhase.COMPOUND,
            COMPOUND_POLICY,
            delta,
            "compound gate passed; animals remain disabled until their task queue is verified",
        )

    return CapitalDecision(
        CapitalPhase.REINVEST,
        REINVEST_POLICY,
        delta,
        "reinvest only after the opening, while preserving tomorrow's labour budget",
    )
