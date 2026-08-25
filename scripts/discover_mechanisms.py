"""Run reproducible economic-mechanism probes and write structured JSON."""

import argparse
import importlib.metadata
import json
import sys
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from kaggle_environments import make
from kaggle_environments.envs.kaggriculture import kaggriculture as official

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.controller import agent_with_policy
from farm_agent.models import (
    AnimalPlan,
    CropPlan,
    ECONOMIC_V5,
    FarmPolicy,
    LandPlan,
    SellingPlan,
)
from farm_agent.telemetry import observation_features, town_signature
from scripts.evaluate import RUNS_DIR, summarize

PRODUCTS = tuple(official.PRODUCTS)
CROPS = tuple(official.CROPS)


def price_curve_rows() -> list[dict[str, Any]]:
    rows = []
    for product in PRODUCTS:
        params = official.MARKET_PARAMS[product]
        baseline = int(params["I0"])
        distances = sorted({
            0, 1, 10, max(1, int(params["T"]) // 2), int(params["T"]),
            int(params["T"]) * 2, int(params["T"]) * 4,
        })
        for side in (-1, 1):
            for distance in distances:
                if distance == 0 and side == 1:
                    continue
                inventory = baseline + side * distance
                rows.append({
                    "factor": "market_price_curve",
                    "product": product,
                    "base_price": int(params["base"]),
                    "baseline_inventory": baseline,
                    "inventory": inventory,
                    "inventory_delta": inventory - baseline,
                    "price": official.market_price(product, inventory),
                    "curve_side": "scarcity" if inventory < baseline else "glut",
                })
    return rows


def static_mechanic_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for crop, facts in official.CROPS.items():
        rows.append({
            "factor": "crop_lifecycle",
            "crop": crop,
            **{key: int(value) if isinstance(value, (int, bool)) else value
               for key, value in facts.items()},
            "base_sale_price": int(official.MARKET_PARAMS[crop]["base"]),
        })
    for index, cost in enumerate(official.LAND_PRICES, start=2):
        rows.append({
            "factor": "land_cost",
            "target_quadrants": index,
            "incremental_cost": int(cost),
        })
    for count in range(9):
        rows.append({
            "factor": "daily_hire_cost",
            "hire_number": count + 1,
            "incremental_cost": int(official._hire_cost(count)),
        })
    for shop, products in official.SHOPS.items():
        rows.append({
            "factor": "town_shop_demand",
            "shop": shop,
            "products": list(products),
            "units_per_tick": 2 if len(products) == 1 else 1,
        })
    return rows


def _single_crop_policy(crop: str) -> FarmPolicy:
    facts = official.CROPS[crop]
    return FarmPolicy(
        crops=(CropPlan(
            crop,
            12,
            int(facts["seed"]),
            int(facts["max_yield_day"]),
            max(0, 29 - int(facts["max_yield_day"])),
        ),),
        max_hands_per_day=4,
        minimum_cash_after_hire=700,
        last_hiring_day=26,
        selling=SellingPlan(0.0, 27, 80),
        land=LandPlan(1, 700, 0, 20),
        operating_cash_reserve=700,
    )


def controlled_policies() -> dict[str, FarmPolicy]:
    policies = {
        f"crop_{crop.lower()}": _single_crop_policy(crop)
        for crop in CROPS
    }
    for hands in (0, 2, 4, 6, 8):
        policies[f"hands_{hands}"] = replace(
            ECONOMIC_V5, max_hands_per_day=hands
        )
    for quadrants in (1, 2, 3, 4):
        policies[f"land_{quadrants}"] = replace(
            ECONOMIC_V5,
            land=replace(ECONOMIC_V5.land, target_quadrants=quadrants),
        )
    for ratio in (0.0, 1.0, 1.1):
        policies[f"sell_{ratio:.1f}"] = replace(
            ECONOMIC_V5,
            selling=replace(ECONOMIC_V5.selling, minimum_price_ratio=ratio),
        )
    policies["animal_goose"] = replace(
        ECONOMIC_V5,
        crops=(*ECONOMIC_V5.crops, CropPlan("WHEAT", 6, 10, 4, 25)),
        animal=AnimalPlan("GOOSE", "COOP", 2, 18),
    )
    policies["animal_cow"] = replace(
        ECONOMIC_V5,
        crops=(*ECONOMIC_V5.crops, CropPlan("WHEAT", 6, 10, 4, 25)),
        animal=AnimalPlan("COW", "PASTURE", 2, 16),
    )
    policies["animal_sheep"] = replace(
        ECONOMIC_V5,
        crops=(*ECONOMIC_V5.crops, CropPlan("WHEAT", 6, 10, 4, 25)),
        animal=AnimalPlan("SHEEP", "PASTURE", 2, 16),
    )
    return policies


def _pass_agent(obs):
    farm = obs["farms"][obs["player"]]
    return {
        "farmer": ["PASS"],
        "hands": [["PASS"] for _ in farm.get("hands", [])],
        "market": [],
    }


def run_controlled(
    name: str, policy: FarmPolicy, seed: int, seat: int
) -> dict[str, Any]:
    daily: list[dict[str, Any]] = []

    def candidate(obs):
        if int(obs.get("hour", 0)) == 0:
            daily.append(observation_features(obs))
        return agent_with_policy(obs, policy)

    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 720, "seed": seed},
        debug=False,
    )
    agents = [candidate, _pass_agent] if seat == 0 else [_pass_agent, candidate]
    env.run(agents)
    final = env.steps[-1]
    own = float(final[seat].reward or 0.0)
    rival = float(final[1 - seat].reward or 0.0)
    final_observation = final[seat].observation
    return {
        "factor": "controlled_policy",
        "scenario": name,
        "seed": seed,
        "seat": seat,
        "policy": asdict(policy),
        "score": own,
        "opponent_score": rival,
        "score_difference": own - rival,
        "outcome": "win" if own > rival else "loss" if own < rival else "tie",
        "status": str(final[seat].status),
        "town_signature": town_signature(final_observation),
        "daily": daily,
    }


def run_passive_town(seed: int) -> dict[str, Any]:
    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 720, "seed": seed},
        debug=False,
    )
    env.run([_pass_agent, _pass_agent])
    daily = []
    for step in range(0, len(env.steps), 24):
        observation = env.steps[step][0].observation
        daily.append({
            "step": step,
            "day": int(observation.get("day", step // 24)),
            "town_signature": town_signature(observation),
            "town_shops": list(observation.town.get("unlocked_shops", [])),
            "market_prices": dict(observation.market.get("prices", {})),
            "market_inventory": dict(observation.market.get("inventory", {})),
        })
    return {"factor": "passive_town", "seed": seed, "daily": daily}


def _summary_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "opponent": "pass",
        "score": record["score"],
        "opponent_score": record["opponent_score"],
        "score_difference": record["score_difference"],
        "outcome": record["outcome"],
        "status": record["status"],
        "elapsed_seconds": 0.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=("quick", "full"), default="full")
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=24000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")

    policies = controlled_policies()
    if args.suite == "quick":
        keep = {
            "crop_melon", "crop_tomato", "hands_4", "hands_8",
            "land_1", "land_2", "sell_0.0", "sell_1.1",
        }
        policies = {name: policy for name, policy in policies.items() if name in keep}

    controlled = []
    town = []
    for seed in range(args.start_seed, args.start_seed + args.seeds):
        town.append(run_passive_town(seed))
        for name, policy in policies.items():
            for seat in (0, 1):
                controlled.append(run_controlled(name, policy, seed, seat))
                print(f"completed {name} seed={seed} seat={seat}")

    grouped = {}
    for name in policies:
        records = [
            _summary_record(record)
            for record in controlled if record["scenario"] == name
        ]
        grouped[name] = summarize(records)
    report = {
        "metadata": {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "schema_version": 1,
            "kaggle_environments": importlib.metadata.version("kaggle-environments"),
            "suite": args.suite,
            "start_seed": args.start_seed,
            "seed_count": args.seeds,
            "opponent": "pass",
            "seats": [0, 1],
        },
        "price_curves": price_curve_rows(),
        "static_mechanics": static_mechanic_rows(),
        "passive_town": town,
        "controlled_runs": controlled,
        "controlled_summary": grouped,
    }
    output = args.output or (
        RUNS_DIR / "mechanisms"
        / f"mechanisms_{args.suite}_{args.start_seed}_{args.seeds}.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Structured mechanism report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
