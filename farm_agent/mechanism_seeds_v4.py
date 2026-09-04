"""Transparent V4 priors distilled from frozen-agent mechanisms, not action tapes."""

from __future__ import annotations

from dataclasses import replace

from .macro_genome_v4 import MacroGenomeV4, migrate_v2_to_v4
from .unified_genome_v2 import BASELINE_UNIFIED_GENOME_V2, UnifiedPolicyGenomeV2


def _seed(name: str, *, cows: int, sheep: int, geese: int = 0, quadrants: int = 3,
          hands: int = 12, pressure: int = 90, melon: int = 12, strawberry: int = 14) -> MacroGenomeV4:
    v2 = replace(
        BASELINE_UNIFIED_GENOME_V2,
        target_cows=cows, target_sheep=sheep, target_geese=geese,
        target_quadrants=quadrants, max_hands=hands,
        melon_plots=melon, strawberry_plots=strawberry, tomato_plots=8,
        animal_purchase_start_day=3, animal_purchase_last_day=12,
        land_purchase_start_day=2, land_purchase_last_day=10,
        crop_stop_day=22, liquidate_day=26, shed_pressure_limit=pressure,
        milk_minimum_price_ratio=1.0, wool_minimum_price_ratio=1.0,
        melon_minimum_price_ratio=1.0, strawberry_minimum_price_ratio=1.0,
        enable_fertilizer=True, fertilizer_max_stock=6,
        fertilize_wheat=True, fertilize_strawberry=True, fertilize_melon=True,
    )
    return migrate_v2_to_v4(v2, mechanism_source=name)


MECHANISM_SEEDS_V4 = {
    "v16_livestock_compound": _seed("v16_livestock_compound", cows=8, sheep=4, pressure=80),
    "v17_storage_compound": _seed("v17_storage_compound", cows=10, sheep=4, pressure=110),
    "v20_adaptive_route_basis": _seed("v20_adaptive_route_basis", cows=9, sheep=4, geese=1, pressure=95),
    "v21_portfolio_basis": _seed("v21_portfolio_basis", cows=10, sheep=4, geese=1, pressure=100),
    "public_state_basis": _seed("public_state_basis", cows=9, sheep=4, geese=1, pressure=100),
    "shop_guard_basis": _seed("shop_guard_basis", cows=8, sheep=4, geese=2, pressure=70),
    "modern_optimization_basis": migrate_v2_to_v4(BASELINE_UNIFIED_GENOME_V2, mechanism_source="modern_optimization_basis"),
}
