"""Screen deliberately different economic mechanisms under one protocol."""

import argparse
import json
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from experiment_agents.land_expansion import LAND_EXPANSION_POLICY
from farm_agent.controller import agent_with_policy
from farm_agent.models import (AnimalPlan, CropPlan, FarmPolicy, LandPlan,
                               SellingPlan)
from scripts.evaluate import RUNS_DIR, resolve_opponents, summarize


def crop_policy(crops, *, hands=8, quadrants=3, reserve=1500, sell_ratio=0.0):
    return FarmPolicy(
        crops=tuple(crops),
        max_hands_per_day=hands,
        minimum_cash_after_hire=min(reserve, 1200),
        last_hiring_day=28,
        selling=SellingPlan(
            minimum_price_ratio=sell_ratio,
            liquidate_from_day=27,
            shed_pressure_limit=80,
        ),
        land=LandPlan(
            target_quadrants=quadrants,
            minimum_cash_after_purchase=reserve,
            earliest_purchase_day=0,
            last_purchase_day=18,
        ),
        operating_cash_reserve=reserve,
    )


def animal_policy(animal, structure, product_crop_count=10):
    return FarmPolicy(
        crops=(CropPlan("WHEAT", product_crop_count, 10, 2, 26),),
        max_hands_per_day=8,
        minimum_cash_after_hire=1000,
        last_hiring_day=28,
        selling=SellingPlan(minimum_price_ratio=0.0, liquidate_from_day=27),
        animal=AnimalPlan(
            animal=animal, structure=structure, target_count=4,
            last_purchase_day=14, care=True, collect_fertilizer=True,
        ),
        land=LandPlan(2, 1000, 0, 15),
        operating_cash_reserve=1000,
    )


BASE_CANDIDATES = {
    "v3": LAND_EXPANSION_POLICY,
    "wheat24": crop_policy((CropPlan("WHEAT", 24, 10, 4, 25),)),
    "carrot24": crop_policy((CropPlan("CARROT", 24, 20, 3, 26),)),
    "tomato16": crop_policy((CropPlan("TOMATO", 16, 50, 8, 18),)),
    "strawberry16": crop_policy((CropPlan("STRAWBERRY", 16, 100, 10, 18),)),
    "melon16": crop_policy((CropPlan("MELON", 16, 80, 12, 17),)),
    "continuous_mix": crop_policy((
        CropPlan("TOMATO", 12, 50, 8, 18),
        CropPlan("STRAWBERRY", 12, 100, 10, 18),
    )),
    "high_value_mix": crop_policy((
        CropPlan("MELON", 16, 80, 12, 17),
        CropPlan("TOMATO", 8, 50, 8, 18),
        CropPlan("STRAWBERRY", 8, 100, 10, 18),
    )),
    "goose4": animal_policy("GOOSE", "COOP"),
    "cow4": animal_policy("COW", "PASTURE"),
    "sheep4": animal_policy("SHEEP", "PASTURE"),
}

CANDIDATES = dict(BASE_CANDIDATES)
CANDIDATES.update({
    "v3_h6": replace(LAND_EXPANSION_POLICY, max_hands_per_day=6),
    "v3_h10": replace(LAND_EXPANSION_POLICY, max_hands_per_day=10),
    "v3_land2": replace(
        LAND_EXPANSION_POLICY,
        land=replace(LAND_EXPANSION_POLICY.land, target_quadrants=2),
    ),
    "v3_land4": replace(
        LAND_EXPANSION_POLICY,
        land=replace(LAND_EXPANSION_POLICY.land, target_quadrants=4,
                     last_purchase_day=22),
    ),
    "v3_hold": replace(
        LAND_EXPANSION_POLICY,
        selling=SellingPlan(1.1, 27, 80),
    ),
})

HIGH_VALUE = BASE_CANDIDATES["high_value_mix"]
CANDIDATES.update({
    "high_value_land2": replace(
        HIGH_VALUE, land=replace(HIGH_VALUE.land, target_quadrants=2)
    ),
    "high_value_h6_land2": replace(
        HIGH_VALUE, max_hands_per_day=6,
        land=replace(HIGH_VALUE.land, target_quadrants=2),
    ),
    "high_value_reserve1000": replace(
        HIGH_VALUE, operating_cash_reserve=1000,
        land=replace(HIGH_VALUE.land, minimum_cash_after_purchase=1000),
    ),
    "melon_cow": replace(
        animal_policy("COW", "PASTURE", 8),
        crops=(CropPlan("MELON", 12, 80, 12, 17),
               CropPlan("WHEAT", 8, 10, 2, 26)),
    ),
    "melon_sheep": replace(
        animal_policy("SHEEP", "PASTURE", 8),
        crops=(CropPlan("MELON", 12, 80, 12, 17),
               CropPlan("WHEAT", 8, 10, 2, 26)),
    ),
    "strawberry_sheep": replace(
        animal_policy("SHEEP", "PASTURE", 8),
        crops=(CropPlan("STRAWBERRY", 10, 100, 10, 18),
               CropPlan("WHEAT", 8, 10, 2, 26)),
    ),
})


def high_value_animal(animal, structure, count):
    base = CANDIDATES["high_value_land2"]
    return replace(
        base,
        crops=(CropPlan("MELON", 14, 80, 12, 17),
               CropPlan("TOMATO", 6, 50, 8, 18),
               CropPlan("STRAWBERRY", 6, 100, 10, 18),
               CropPlan("WHEAT", 6, 10, 2, 26)),
        animal=AnimalPlan(
            animal=animal, structure=structure, target_count=count,
            last_purchase_day=14, care=True, collect_fertilizer=True,
        ),
    )


CANDIDATES.update({
    "high_value_cow1": high_value_animal("COW", "PASTURE", 1),
    "high_value_cow2": high_value_animal("COW", "PASTURE", 2),
    "high_value_sheep1": high_value_animal("SHEEP", "PASTURE", 1),
    "high_value_sheep2": high_value_animal("SHEEP", "PASTURE", 2),
})


def v5_portfolio(melon, tomato, strawberry, *, sell_ratio=0.0,
                 dynamic=False, reserve=1500):
    return FarmPolicy(
        crops=(CropPlan("MELON", melon, 80, 12, 17),
               CropPlan("TOMATO", tomato, 50, 8, 18),
               CropPlan("STRAWBERRY", strawberry, 100, 10, 18)),
        max_hands_per_day=8, minimum_cash_after_hire=1200,
        last_hiring_day=28,
        selling=SellingPlan(sell_ratio, 27, 80),
        land=LandPlan(2, reserve, 0, 18),
        operating_cash_reserve=reserve,
        dynamic_crop_ranking=dynamic,
    )


CANDIDATES.update({
    "v5_balanced_dynamic": v5_portfolio(16, 8, 8, dynamic=True),
    "v5_balanced_hold105": v5_portfolio(16, 8, 8, sell_ratio=1.05),
    "v5_balanced_dynamic_hold105": v5_portfolio(
        16, 8, 8, sell_ratio=1.05, dynamic=True),
    "v5_melon20": v5_portfolio(20, 6, 6),
    "v5_continuous_heavy": v5_portfolio(12, 10, 10),
    "v5_strawberry_heavy": v5_portfolio(16, 6, 10),
    "v5_tomato_heavy": v5_portfolio(16, 10, 6),
    "v5_dense": v5_portfolio(20, 10, 10),
    "v5_reserve1200": v5_portfolio(16, 8, 8, reserve=1200),
    "v5_hold110": v5_portfolio(16, 8, 8, sell_ratio=1.10),
})


def play(policy, opponent_name, opponent_spec, seed, seat):
    def candidate(obs):
        return agent_with_policy(obs, policy)

    env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed},
               debug=False)
    env.run([candidate, opponent_spec] if seat == 0 else [opponent_spec, candidate])
    final = env.steps[-1]
    own, rival = final[seat], final[1 - seat]
    score, rival_score = float(own.reward or 0), float(rival.reward or 0)
    errors = sum(
        bool(logs[seat].get("stderr", "")) for logs in env.logs
        if isinstance(logs, list) and len(logs) > seat
    )
    return {
        "candidate": "", "opponent": opponent_name, "seed": seed, "seat": seat,
        "score": score, "opponent_score": rival_score,
        "score_difference": score - rival_score,
        "outcome": "win" if score > rival_score else "loss" if score < rival_score else "tie",
        "status": str(own.status), "agent_error_turns": errors,
        "elapsed_seconds": 0.0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidates", nargs="+", choices=tuple(CANDIDATES),
                        default=list(CANDIDATES))
    parser.add_argument("--opponents", nargs="+", default=["starter", "k005_balanced"])
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=23000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    results = {}
    all_records = []
    for name in args.candidates:
        records = []
        for opponent_name, opponent_spec in opponents:
            for seed in range(args.start_seed, args.start_seed + args.seeds):
                for seat in (0, 1):
                    record = play(CANDIDATES[name], opponent_name, opponent_spec, seed, seat)
                    record["candidate"] = name
                    records.append(record)
        results[name] = summarize(records)
        all_records.extend(records)
        print(name, json.dumps(results[name]))
    report = {
        "metadata": {"created_at": datetime.now().astimezone().isoformat(),
                     "opponents": args.opponents, "start_seed": args.start_seed,
                     "seed_count": args.seeds},
        "results": results, "games": all_records,
    }
    output = args.output or RUNS_DIR / "economic_discovery.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
