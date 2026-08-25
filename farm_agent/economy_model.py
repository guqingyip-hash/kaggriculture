"""Pure crop-return and land-investment estimates for strategic screening."""

from dataclasses import dataclass

from .models import CropPlan


@dataclass(frozen=True)
class CropEconomics:
    first_yield_day: int
    max_yield: int
    ongoing: bool
    production_interval: int = 0


CROP_ECONOMICS = {
    "WHEAT": CropEconomics(2, 6, False),
    "CARROT": CropEconomics(2, 4, False),
    "TOMATO": CropEconomics(8, 4, True, 1),
    "STRAWBERRY": CropEconomics(10, 4, True, 2),
    "MELON": CropEconomics(10, 6, False),
}


def projected_crop_profit(
    plan: CropPlan, *, current_price: int, remaining_days: int,
    opponent_plots: int = 0, opponent_supply_discount: float = 0.015,
) -> float:
    """Conservative gross-margin estimate before labour and travel costs."""
    facts = CROP_ECONOMICS[plan.crop]
    if remaining_days < facts.first_yield_day:
        return -float(plan.seed_price)
    effective_price = max(
        1.0, current_price * (1.0 - min(0.5, opponent_plots * opponent_supply_discount))
    )
    units = facts.max_yield
    return units * effective_price - plan.seed_price


def projected_land_profit(
    crops: tuple[CropPlan, ...], *, prices: dict[str, int], remaining_days: int,
    land_cost: int, usable_new_plots: int, opponent_crops: dict[str, int] | None = None,
    labour_cost_per_plot: float = 20.0,
) -> float:
    """Estimate one land purchase using the best currently viable crop."""
    opponent = opponent_crops or {}
    margins = [
        projected_crop_profit(
            plan, current_price=int(prices.get(plan.crop, 0) or 1),
            remaining_days=remaining_days,
            opponent_plots=int(opponent.get(plan.crop, 0)),
        )
        for plan in crops
    ]
    best_margin = max(margins, default=0.0)
    return usable_new_plots * max(0.0, best_margin - labour_cost_per_plot) - land_cost
