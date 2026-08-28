"""Controlled, reproducible market-mechanism experiments.

This is a causal lab, not a candidate search.  The focal farm always uses the
same production policy.  Its opponent uses the same hold policy in every
regime; the sole intervention is whether and when it releases its held premium
inventory.  Matched seeds and both seats therefore isolate the public-market
effect of a supply shock as far as the environment permits.

The output intentionally includes raw daily and event-hour traces.  A final
score alone cannot tell whether a treatment changed price, Town consumption,
inventory, or execution capacity.
"""

import argparse
import importlib.metadata
import json
import sys
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.controller import agent_with_policy
from farm_agent.models import (
    ECONOMIC_V5,
    CropPlan,
    FarmPolicy,
    LandPlan,
    SellingPlan,
)
from farm_agent.telemetry import action_features, observation_features, town_signature
from scripts.evaluate import RUNS_DIR

PREMIUM_PRODUCTS = ("MELON", "TOMATO", "STRAWBERRY")
BUYABLE_PRODUCTS = ("WHEAT", "FERTILIZER")
DEFAULT_SHOCK_DAYS = (12, 18, 24)

# The control and every treatment share this exact economic policy.  The high
# sell threshold makes harvested goods remain in the shed until our one
# explicit release intervention.
HOLD_POLICY = replace(
    ECONOMIC_V5,
    selling=SellingPlan(
        minimum_price_ratio=9.0,
        liquidate_from_day=29,
        shed_pressure_limit=100,
    ),
)

# The ordinary V5 composition has not harvested TOMATO or STRAWBERRY by the
# original day-18 intervention point.  These producer policies make the
# product-layer experiment meaningful: both control and treatment use the same
# dedicated grower, differing only in the one forced market order.
PRODUCT_FACTS = {
    "TOMATO": (50, 8),
    "STRAWBERRY": (100, 10),
}


def supply_policy_for(products: tuple[str, ...]) -> FarmPolicy:
    """Return an early, single-product producer for a valid supply shock."""
    if len(products) != 1 or products[0] not in PRODUCT_FACTS:
        return HOLD_POLICY
    product = products[0]
    seed_price, harvest_age_days = PRODUCT_FACTS[product]
    return FarmPolicy(
        crops=(CropPlan(product, 24, seed_price, harvest_age_days, 29),),
        max_hands_per_day=8,
        minimum_cash_after_hire=1_200,
        last_hiring_day=28,
        selling=HOLD_POLICY.selling,
        land=LandPlan(2, 1_500, 0, 18),
        operating_cash_reserve=1_500,
    )


def shock_regimes(
    shock_days: tuple[int, ...] = DEFAULT_SHOCK_DAYS, *, operation: str = "SELL"
) -> dict[str, int | None]:
    """Return a no-release control plus one isolated release treatment/day."""
    prefix = "release" if operation == "SELL" else "buy"
    return {"control_hold": None, **{f"{prefix}_day_{day}": day for day in shock_days}}


def _pass_action(obs: dict[str, Any]) -> dict[str, list[Any]]:
    farm = obs["farms"][int(obs.get("player", 0))]
    return {
        "farmer": ["PASS"],
        "hands": [["PASS"] for _ in farm.get("hands", [])],
        "market": [],
    }


def shock_orders(
    obs: dict[str, Any], *, operation: str, products: tuple[str, ...],
    max_units_per_product: int | None = None,
) -> list[list[Any]]:
    """Build valid bounded SELL or BUY_PRODUCT shock orders."""
    shed = (obs.get("private", {}) or {}).get("shed", {}) or {}
    orders = []
    for product in products:
        if operation == "SELL":
            quantity = int(shed.get(product, 0) or 0)
            if max_units_per_product is not None:
                quantity = min(quantity, max_units_per_product)
        else:
            quantity = max_units_per_product or 1
        if quantity > 0:
            orders.append([operation, product, quantity])
    return orders[:10]


def release_orders(
    obs: dict[str, Any], *, max_units_per_product: int | None = None
) -> list[list[Any]]:
    """Compatibility helper for the original premium-goods sale probe."""
    return shock_orders(
        obs,
        operation="SELL",
        products=PREMIUM_PRODUCTS,
        max_units_per_product=max_units_per_product,
    )


def make_hold_release_agent(
    release_day: int | None, *, operation: str = "SELL",
    products: tuple[str, ...] = PREMIUM_PRODUCTS,
    max_units_per_product: int | None = None,
    base_policy: FarmPolicy = HOLD_POLICY,
) -> Callable[[dict[str, Any]], dict[str, list[Any]]]:
    """Return the shared hold policy, optionally with one scheduled release."""
    released = False

    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        nonlocal released
        action = agent_with_policy(obs, base_policy)
        if (
            release_day is not None
            and not released
            and int(obs.get("day", -1)) == release_day
            and int(obs.get("hour", -1)) == 0
        ):
            orders = shock_orders(
                obs,
                operation=operation,
                products=products,
                max_units_per_product=max_units_per_product,
            )
            if orders:
                # Under this hold policy market is normally empty.  Preserve
                # any legal policy orders rather than silently discarding them.
                action = dict(action)
                action["market"] = [*action.get("market", []), *orders][:10]
                released = True
        return action

    return agent


def _market_snapshot(obs: dict[str, Any]) -> dict[str, Any]:
    features = observation_features(obs)
    return {
        "step": features["step"],
        "day": features["day"],
        "hour": features["hour"],
        "focal_money": features["own"]["money"],
        "opponent_money": features["opponent"]["money"],
        "opponent_tile_counts": features["opponent"]["tile_counts"],
        "focal_shed": features["shed"],
        "market_prices": features["market_prices"],
        "market_inventory": features["market_inventory"],
        "town_shops": features["town_shops"],
    }


def run_regime(
    *, regime: str, release_day: int | None, seed: int, seat: int,
    focal_policy: FarmPolicy = ECONOMIC_V5, episode_steps: int = 720,
    operation: str = "SELL", products: tuple[str, ...] = PREMIUM_PRODUCTS,
    max_units_per_product: int | None = None,
    recovery_hours: int = 48,
    opponent_policy: FarmPolicy = HOLD_POLICY,
) -> dict[str, Any]:
    """Run one matched causal trial and capture daily plus event-hour traces."""
    daily: list[dict[str, Any]] = []
    event_hours: list[dict[str, Any]] = []
    focal_actions: list[dict[str, Any]] = []
    opponent_actions: list[dict[str, Any]] = []
    focal_last = _pass_action
    opponent_last = _pass_action

    def focal(obs: dict[str, Any]) -> dict[str, list[Any]]:
        nonlocal focal_last
        if int(obs.get("hour", 0)) == 0:
            daily.append(_market_snapshot(obs))
        step = int(obs.get("step", 0))
        shock_step = (release_day or 0) * 24
        if release_day is not None and shock_step - 1 <= step <= shock_step + recovery_hours:
            event_hours.append(_market_snapshot(obs))
        focal_last = agent_with_policy(obs, focal_policy)
        if int(obs.get("hour", 0)) == 0:
            focal_actions.append({
                "day": int(obs.get("day", 0)),
                "action": action_features(focal_last),
            })
        return focal_last

    opponent_core = make_hold_release_agent(
        release_day,
        operation=operation,
        products=products,
        max_units_per_product=max_units_per_product,
        base_policy=opponent_policy,
    )

    def opponent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        nonlocal opponent_last
        opponent_last = opponent_core(obs)
        if int(obs.get("hour", 0)) == 0:
            opponent_actions.append({
                "day": int(obs.get("day", 0)),
                "action": action_features(opponent_last),
            })
        return opponent_last

    env = make(
        "kaggriculture",
        configuration={"episodeSteps": episode_steps, "seed": seed},
        debug=False,
    )
    agents = [focal, opponent] if seat == 0 else [opponent, focal]
    env.run(agents)
    final = env.steps[-1]
    own = final[seat]
    rival = final[1 - seat]
    final_obs = own.observation
    return {
        "regime": regime,
        "release_day": release_day,
        "operation": operation,
        "products": list(products),
        "max_units_per_product": max_units_per_product,
        "recovery_hours": recovery_hours,
        "seed": seed,
        "seat": seat,
        "focal_policy": asdict(focal_policy),
        "opponent_hold_policy": asdict(opponent_policy),
        "score": float(own.reward or 0.0),
        "opponent_score": float(rival.reward or 0.0),
        "score_difference": float(own.reward or 0.0) - float(rival.reward or 0.0),
        "outcome": (
            "win" if (own.reward or 0.0) > (rival.reward or 0.0)
            else "loss" if (own.reward or 0.0) < (rival.reward or 0.0)
            else "tie"
        ),
        "status": str(own.status),
        "final_town_signature": town_signature(final_obs),
        "daily": daily,
        "event_hours": event_hours,
        "focal_day0_actions": focal_actions,
        "opponent_day0_actions": opponent_actions,
    }


def regime_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    scores = [record["score"] for record in records]
    differences = [record["score_difference"] for record in records]
    return {
        "games": len(records),
        "mean_focal_score": round(sum(scores) / len(scores), 3),
        "min_focal_score": min(scores),
        "mean_score_difference": round(sum(differences) / len(differences), 3),
        "wins": sum(record["outcome"] == "win" for record in records),
        "losses": sum(record["outcome"] == "loss" for record in records),
        "ties": sum(record["outcome"] == "tie" for record in records),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--start-seed", type=int, default=26000)
    parser.add_argument("--shock-days", default="12,18,24")
    parser.add_argument("--operation", choices=("SELL", "BUY_PRODUCT"), default="SELL")
    parser.add_argument(
        "--products", default=",".join(PREMIUM_PRODUCTS),
        help="comma-separated products; SELL accepts premium products, BUY_PRODUCT accepts WHEAT/FERTILIZER",
    )
    parser.add_argument("--episode-steps", type=int, default=720)
    parser.add_argument("--recovery-hours", type=int, default=48)
    parser.add_argument(
        "--producer", choices=("hold", "single_product"), default="hold",
        help="single_product grows TOMATO/STRAWBERRY early so day-18 sale shocks are non-empty",
    )
    parser.add_argument(
        "--max-release-per-product", type=int, default=None,
        help="cap each released premium product; omit to release all held units",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    shock_days = tuple(sorted({int(value) for value in args.shock_days.split(",")}))
    if not shock_days or any(day < 0 or day > 29 for day in shock_days):
        parser.error("--shock-days must be day values in [0, 29]")
    if args.max_release_per_product is not None and args.max_release_per_product < 1:
        parser.error("--max-release-per-product must be positive")
    if args.recovery_hours < 1:
        parser.error("--recovery-hours must be positive")
    products = tuple(sorted({value.strip().upper() for value in args.products.split(",") if value.strip()}))
    legal_products = PREMIUM_PRODUCTS if args.operation == "SELL" else BUYABLE_PRODUCTS
    if not products or any(product not in legal_products for product in products):
        parser.error(f"--products must be drawn from {legal_products} for {args.operation}")
    if args.producer == "single_product" and (
        args.operation != "SELL" or len(products) != 1 or products[0] not in PRODUCT_FACTS
    ):
        parser.error("--producer single_product requires SELL and exactly TOMATO or STRAWBERRY")
    opponent_policy = supply_policy_for(products) if args.producer == "single_product" else HOLD_POLICY

    regimes = shock_regimes(shock_days, operation=args.operation)
    records: list[dict[str, Any]] = []
    for regime, release_day in regimes.items():
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                record = run_regime(
                    regime=regime,
                    release_day=release_day,
                    seed=seed,
                    seat=seat,
                    episode_steps=args.episode_steps,
                    operation=args.operation,
                    products=products,
                    max_units_per_product=args.max_release_per_product,
                    recovery_hours=args.recovery_hours,
                    opponent_policy=opponent_policy,
                )
                records.append(record)
                print(
                    f"completed regime={regime} seed={seed} seat={seat} "
                    f"score={record['score']:.0f}"
                )

    grouped = {
        regime: regime_summary([r for r in records if r["regime"] == regime])
        for regime in regimes
    }
    control_score = grouped["control_hold"]["mean_focal_score"]
    for regime, summary in grouped.items():
        summary["mean_score_delta_vs_control"] = round(
            summary["mean_focal_score"] - control_score, 3
        )
    report = {
        "metadata": {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "schema_version": 1,
            "experiment": "matched_opponent_hold_release_market_shock",
            "environment_version": importlib.metadata.version("kaggle-environments"),
            "seeds": args.seeds,
            "start_seed": args.start_seed,
            "seats": [0, 1],
            "episode_steps": args.episode_steps,
            "products": list(PREMIUM_PRODUCTS),
            "shock_products": list(products),
            "operation": args.operation,
            "max_release_per_product": args.max_release_per_product,
            "recovery_hours": args.recovery_hours,
            "producer": args.producer,
            "interpretation": (
                "The focal policy and opponent hold policy are fixed. The only "
                "treatment is a one-time forced release of held premium goods."
            ),
        },
        "regimes": regimes,
        "summary": grouped,
        "records": records,
    }
    output = args.output or (
        RUNS_DIR / "mechanisms" / f"market_lab_{args.start_seed}_{args.seeds}.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(grouped, indent=2))
    print(f"Market-lab report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
