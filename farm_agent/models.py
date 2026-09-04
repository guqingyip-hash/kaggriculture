"""Stable data models and named policies."""

from dataclasses import dataclass
from typing import Any

Position = tuple[int, int]
Action = list[Any]
Tile = Any


@dataclass(frozen=True)
class CropPlan:
    crop: str
    target_plots: int
    seed_price: int
    harvest_age_days: int
    last_planting_day: int


@dataclass(frozen=True)
class SellingPlan:
    """Rules for deciding when stored products become cash."""

    minimum_price_ratio: float = 0.0
    liquidate_from_day: int = 27
    shed_pressure_limit: int = 80
    impact_sorted: bool = False
    # Optional product-level overrides.  Keeping these as immutable pairs
    # preserves a hashable, serializable policy object while allowing a
    # strategy to hold premium products longer than staple products.
    product_minimum_price_ratios: tuple[tuple[str, float], ...] = ()

    def minimum_ratio_for(self, product: str) -> float:
        """Return a product override, falling back to the global threshold."""
        return dict(self.product_minimum_price_ratios).get(
            product, self.minimum_price_ratio
        )


@dataclass(frozen=True)
class FertilizerPlan:
    enabled: bool = False
    target_crops: tuple[str, ...] = ("WHEAT", "CARROT")
    max_stock: int = 0
    maximum_buy_price: int = 100


@dataclass(frozen=True)
class AnimalPlan:
    animal: str = "GOOSE"
    structure: str = "COOP"
    target_count: int = 0
    last_purchase_day: int = 20
    care: bool = True
    collect_fertilizer: bool = True
    buy_feed: bool = False
    # A genome-controlled operating reserve for feed-dependent herds.  Keep
    # the legacy value so existing policies retain their semantics.
    feed_reserve_days: int = 3
    # Capital timing controls.  Defaults reproduce the original behaviour:
    # buy as early as possible and fill the affordable deficit in one order.
    earliest_purchase_day: int = 0
    max_daily_purchase: int = 99
    minimum_cash_after_purchase: int = 0


@dataclass(frozen=True)
class LandPlan:
    """Rules for unlocking the remaining farm quadrants."""

    target_quadrants: int = 1
    minimum_cash_after_purchase: int = 0
    earliest_purchase_day: int = 0
    last_purchase_day: int = 29
    minimum_productive_occupancy: float = 0.0
    seed_budget_after_purchase: int = 0
    maximum_purchase_budget: int = 1_000_000


@dataclass(frozen=True)
class ExecutionOptions:
    """Cohesive executor feature profile.

    Experimental execution behavior used to be represented by five booleans
    threaded through the controller and planner.  Keeping them in one value
    object makes tested profiles explicit and prevents accidental mixtures.
    """

    feasible_deadlines: bool = False
    reserve_targets: bool = False
    transport_priority: bool = False
    transport_priority_from_day: int | None = None
    value_gated_chains: bool = False
    # Numeric scheduler controls live in ExecutionGenome.  These defaults
    # exactly reproduce the legacy E2 utility formula.
    deadline_weight: float = 1.0
    travel_cost_weight: float = 4.0
    task_switch_penalty: float = 0.0
    persistent_task_bonus: float | None = None
    transport_value_threshold: float = 0.0
    reservation_strength: float = 1.0
    # Continuous retention value for an already-reserved task target.  This
    # gives V3.1 a real numeric reservation effect rather than a threshold.
    reservation_retention_bonus: float = 0.0
    day_end_feasibility_margin: int = 0
    chain_commitment_hours: int = 0
    # V3 execution genes.  They are immutable and declarative so the planner
    # remains the sole component that emits primitive Kaggriculture actions.
    # Empty/default values reproduce the established V2 executor exactly.
    task_priority_multipliers: tuple[tuple[str, float], ...] = ()
    worker_role_mode: str = "generalist"
    interrupt_policy: str = "legacy"


DEFAULT_EXECUTION = ExecutionOptions()
DEADLINE_ONLY_EXECUTION = ExecutionOptions(feasible_deadlines=True)
DEADLINE_RESERVATION_EXECUTION = ExecutionOptions(
    feasible_deadlines=True,
    reserve_targets=True,
)
TRANSPORT_ONLY_EXECUTION = ExecutionOptions(transport_priority=True)
EXECUTION_V2 = ExecutionOptions(
    feasible_deadlines=True,
    reserve_targets=True,
    transport_priority=True,
)
VALUE_GATED_CHAIN_EXECUTION = ExecutionOptions(
    feasible_deadlines=True,
    reserve_targets=True,
    value_gated_chains=True,
)


@dataclass(frozen=True)
class FarmPolicy:
    crops: tuple[CropPlan, ...]
    max_hands_per_day: int = 0
    minimum_cash_after_hire: int = 0
    last_hiring_day: int = 29
    selling: SellingPlan = SellingPlan()
    fertilizer: FertilizerPlan = FertilizerPlan()
    animal: AnimalPlan = AnimalPlan()
    # Multi-species herd spec; when non-empty it overrides `animal`.
    animals: tuple[AnimalPlan, ...] = ()
    land: LandPlan = LandPlan()
    operating_cash_reserve: int = 0
    quadrant_scheduling: bool = False
    dynamic_crop_ranking: bool = False
    workload_based_hiring: bool = False
    productive_hours_per_unit: int = 20
    global_task_scheduling: bool = False
    persistent_task_bonus: float = 30.0
    execution: ExecutionOptions = DEFAULT_EXECUTION
    # Optional total workforce target. None preserves legacy daily-cap logic.
    target_hands: int | None = None


def animal_plans(policy: FarmPolicy) -> tuple[AnimalPlan, ...]:
    """Configured herd spec: `animals` when set, else the legacy `animal`."""
    return policy.animals if policy.animals else (policy.animal,)


@dataclass(frozen=True)
class UnitPlan:
    """One unit action plus the reservations it creates."""

    action: Action
    target: Position | None = None
    planted_crop: str | None = None


WHEAT_4 = FarmPolicy((CropPlan("WHEAT", 4, 10, 4, 25),))
CARROT_4 = FarmPolicy((CropPlan("CARROT", 4, 20, 3, 26),))
MIXED_2X2 = FarmPolicy((
    CropPlan("WHEAT", 2, 10, 4, 25),
    CropPlan("CARROT", 2, 20, 3, 26),
))
ROBUST_W4_C2 = FarmPolicy((
    CropPlan("WHEAT", 4, 10, 4, 24),
    CropPlan("CARROT", 2, 20, 2, 25),
))
BALANCED8_THREE_HANDS = FarmPolicy(
    (
        CropPlan("WHEAT", 4, 10, 3, 26),
        CropPlan("CARROT", 4, 20, 3, 25),
    ),
    max_hands_per_day=3,
    minimum_cash_after_hire=500,
    last_hiring_day=25,
)

# Promoted K-009 baseline. Keep the deployed policy in the production package
# so the root entry point, evaluator, and archive cannot drift onto copies.
ECONOMIC_V5 = FarmPolicy(
    crops=(
        CropPlan("MELON", 20, 80, 12, 17),
        CropPlan("TOMATO", 10, 50, 8, 18),
        CropPlan("STRAWBERRY", 10, 100, 10, 18),
    ),
    max_hands_per_day=8,
    minimum_cash_after_hire=1200,
    last_hiring_day=28,
    selling=SellingPlan(0.0, 27, 80),
    land=LandPlan(2, 1500, 0, 18),
    operating_cash_reserve=1500,
)

# Experimental K-006 composition. It is intentionally not the default until
# evaluation shows that its extra production chain beats the crop baseline.
ECONOMIC_GOOSE = FarmPolicy(
    BALANCED8_THREE_HANDS.crops,
    max_hands_per_day=3,
    minimum_cash_after_hire=500,
    last_hiring_day=25,
    selling=SellingPlan(minimum_price_ratio=0.9, liquidate_from_day=27),
    fertilizer=FertilizerPlan(
        enabled=True,
        target_crops=("WHEAT", "CARROT"),
        max_stock=1,
        maximum_buy_price=100,
    ),
    animal=AnimalPlan(target_count=1, last_purchase_day=18),
)
