"""Collect public-state rows for heterogeneous market observability tests.

The experiment changes only the opponent production schedule.  The focal
policy is fixed.  Every row uses information visible to the focal agent and is
labelled with the public price change 12 and 24 hours later.
"""

import argparse
import importlib.metadata
import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.controller import agent_with_policy
from farm_agent.dataset import partition_axes
from farm_agent.models import ECONOMIC_V5, CropPlan, FarmPolicy, LandPlan, SellingPlan
from farm_agent.telemetry import observation_features, town_signature

PRODUCTS = ("WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON")
HARVEST_AGE = {"WHEAT": 4, "CARROT": 3, "TOMATO": 8,
               "STRAWBERRY": 10, "MELON": 12}
SEED_PRICE = {"WHEAT": 10, "CARROT": 20, "TOMATO": 50,
              "STRAWBERRY": 100, "MELON": 80}
HORIZONS = (12, 24)


@dataclass(frozen=True)
class ProducerScenario:
    name: str
    start_day: int
    crops: tuple[tuple[str, int], ...]
    target_quadrants: int = 2


SCENARIOS = (
    ProducerScenario("tomato_early_small", 0, (("TOMATO", 6),)),
    ProducerScenario("tomato_early_large", 0, (("TOMATO", 20),)),
    ProducerScenario("tomato_mid_large", 6, (("TOMATO", 20),)),
    ProducerScenario("tomato_late_large", 12, (("TOMATO", 20),)),
    ProducerScenario("strawberry_early_small", 0, (("STRAWBERRY", 6),)),
    ProducerScenario("strawberry_early_large", 0, (("STRAWBERRY", 20),)),
    ProducerScenario("strawberry_mid_large", 6, (("STRAWBERRY", 20),)),
    ProducerScenario(
        "mixed_late", 10, (("TOMATO", 8), ("STRAWBERRY", 8), ("MELON", 8)),
    ),
)


def producer_policy(scenario: ProducerScenario) -> FarmPolicy:
    return FarmPolicy(
        crops=tuple(
            CropPlan(crop, target, SEED_PRICE[crop], HARVEST_AGE[crop], 28)
            for crop, target in scenario.crops
        ),
        max_hands_per_day=8,
        minimum_cash_after_hire=900,
        last_hiring_day=27,
        selling=SellingPlan(0.0, 27, 80),
        land=LandPlan(scenario.target_quadrants, 1_000, 0, 20),
        operating_cash_reserve=900,
    )


def pass_action(obs: dict[str, Any]) -> dict[str, list[Any]]:
    farm = obs["farms"][int(obs.get("player", 0))]
    return {
        "farmer": ["PASS"],
        "hands": [["PASS"] for _ in farm.get("hands", [])],
        "market": [],
    }


def delayed_policy_agent(
    scenario: ProducerScenario,
) -> Callable[[dict[str, Any]], dict[str, list[Any]]]:
    policy = producer_policy(scenario)

    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        if int(obs.get("day", 0)) < scenario.start_day:
            return pass_action(obs)
        return agent_with_policy(obs, policy)

    return agent


def opponent_crop_features(obs: dict[str, Any]) -> dict[str, float]:
    """Extract only publicly visible crop quantity and stage features."""
    player = int(obs.get("player", 0))
    farms = obs.get("farms", [])
    opponent = farms[1 - player] if len(farms) > 1 else {}
    day = int(obs.get("day", 0))
    crops: dict[str, list[int]] = {product: [] for product in PRODUCTS}
    for board_row in opponent.get("tiles", []):
        for tile in board_row:
            if not isinstance(tile, dict) or tile.get("kind") != "PLANT":
                continue
            crop = str(tile.get("crop", ""))
            if crop in crops:
                crops[crop].append(max(0, day - int(tile.get("planted_day", day))))

    result: dict[str, float] = {}
    all_ages: list[int] = []
    for crop in PRODUCTS:
        ages = crops[crop]
        all_ages.extend(ages)
        mature_age = HARVEST_AGE[crop]
        result[f"opponent_count_{crop}"] = float(len(ages))
        result[f"opponent_mean_age_{crop}"] = (
            float(sum(ages) / len(ages)) if ages else 0.0
        )
        result[f"opponent_near_mature_{crop}"] = float(
            sum(age >= mature_age - 1 for age in ages)
        )
    result["opponent_total_plants"] = float(len(all_ages))
    result["opponent_mean_age_all"] = (
        float(sum(all_ages) / len(all_ages)) if all_ages else 0.0
    )
    return result


def public_snapshot(obs: dict[str, Any]) -> dict[str, Any]:
    features = observation_features(obs)
    return {
        "step": features["step"],
        "day": features["day"],
        "hour": features["hour"],
        "market_prices": features["market_prices"],
        "market_inventory": features["market_inventory"],
        "town_shop_counts": dict(Counter(features["town_shops"])),
        "opponent_money": features["opponent"]["money"],
        "opponent_hands": features["opponent"]["hands"],
        "opponent_quadrants": len(features["opponent"]["unlocked_quadrants"]),
        **opponent_crop_features(obs),
    }


def labelled_rows(
    snapshots: list[dict[str, Any]], *, scenario: ProducerScenario,
    seed: int, seat: int, sample_every: int,
) -> list[dict[str, Any]]:
    by_step = {int(snapshot["step"]): snapshot for snapshot in snapshots}
    signature = "observability|" + scenario.name
    partitions = partition_axes(
        seed=seed, opponent=scenario.name, town_signature=signature
    )
    rows = []
    for step, current in sorted(by_step.items()):
        if step % sample_every != 0:
            continue
        history_12 = by_step.get(step - 12)
        history_24 = by_step.get(step - 24)
        for product in PRODUCTS:
            if product not in current["market_prices"]:
                continue
            row = {
                "scenario": scenario.name,
                "scenario_start_day": scenario.start_day,
                "scenario_crops": [list(item) for item in scenario.crops],
                "seed": seed,
                "seat": seat,
                **partitions,
                **current,
                "product": product,
                "price_trend_12": (
                    current["market_prices"][product]
                    - history_12["market_prices"][product]
                    if history_12 else 0
                ),
                "price_trend_24": (
                    current["market_prices"][product]
                    - history_24["market_prices"][product]
                    if history_24 else 0
                ),
            }
            for horizon in HORIZONS:
                future = by_step.get(step + horizon)
                row[f"price_delta_{horizon}"] = (
                    future["market_prices"][product]
                    - current["market_prices"][product]
                    if future else None
                )
            if all(row[f"price_delta_{h}"] is not None for h in HORIZONS):
                rows.append(row)
    return rows


def run_game(
    scenario: ProducerScenario, *, seed: int, seat: int,
    episode_steps: int, sample_every: int,
) -> list[dict[str, Any]]:
    snapshots: list[dict[str, Any]] = []

    def focal(obs: dict[str, Any]) -> dict[str, list[Any]]:
        snapshots.append(public_snapshot(obs))
        return agent_with_policy(obs, ECONOMIC_V5)

    opponent = delayed_policy_agent(scenario)
    agents = [focal, opponent] if seat == 0 else [opponent, focal]
    env = make(
        "kaggriculture",
        configuration={"episodeSteps": episode_steps, "seed": seed},
        debug=False,
    )
    env.run(agents)
    return labelled_rows(
        snapshots, scenario=scenario, seed=seed, seat=seat,
        sample_every=sample_every,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--start-seed", type=int, default=26300)
    parser.add_argument("--episode-steps", type=int, default=720)
    parser.add_argument("--sample-every", type=int, default=6)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seeds < 1 or args.sample_every < 1:
        parser.error("--seeds and --sample-every must be positive")

    rows = []
    for scenario in SCENARIOS:
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                game_rows = run_game(
                    scenario, seed=seed, seat=seat,
                    episode_steps=args.episode_steps,
                    sample_every=args.sample_every,
                )
                rows.extend(game_rows)
                print(
                    f"completed scenario={scenario.name} seed={seed} "
                    f"seat={seat} rows={len(game_rows)}"
                )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )
    manifest = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "schema_version": 1,
        "experiment": "heterogeneous_opponent_market_observability",
        "environment_version": importlib.metadata.version("kaggle-environments"),
        "seeds": args.seeds,
        "start_seed": args.start_seed,
        "seats": [0, 1],
        "sample_every": args.sample_every,
        "horizons": list(HORIZONS),
        "products": list(PRODUCTS),
        "scenarios": [asdict(scenario) for scenario in SCENARIOS],
        "rows": len(rows),
        "output": str(args.output),
    }
    manifest_path = args.output.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Dataset saved to: {args.output.resolve()}")
    print(f"Manifest saved to: {manifest_path.resolve()}")


if __name__ == "__main__":
    main()
