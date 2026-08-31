"""Build a self-generated, stratified V5 macro population under fixed E2.

The source data are our own V4 labels.  Capacity bands intentionally include
under-capacity and over-capacity controls so the later surrogate sees failure
modes as well as promising routes.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from datetime import datetime
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.staged_capacity_v5 import StagedCapacityGenomeV5, repair_staged_capacity_v5, staged_genome_v5_dict
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict


CROPS = ("wheat", "carrot", "tomato", "strawberry", "melon")


def distribute(total: int, weights: list[float]) -> list[int]:
    raw = [total * weight / sum(weights) for weight in weights]
    values = [math.floor(value) for value in raw]
    for index in sorted(range(len(values)), key=lambda item: raw[item] - values[item], reverse=True)[:total - sum(values)]:
        values[index] += 1
    return values


def make_candidate(parent, band: str, rng: random.Random) -> StagedCapacityGenomeV5:
    # tuple order is bootstrap crop range, production crop range, herd range,
    # first-ramp deadline range, second-ramp deadline range.
    settings = {
        "under_capacity": ((1, 4), (4, 12), (0, 6), (4, 8), (8, 12)),
        "conservative": ((8, 14), (12, 24), (7, 11), (5, 8), (9, 13)),
        "medium": ((12, 20), (25, 45), (9, 15), (5, 8), (10, 14)),
        "high_staged": ((16, 28), (45, 70), (12, 20), (5, 8), (10, 15)),
        "over_capacity": ((20, 34), (70, 100), (20, 32), (4, 7), (8, 13)),
    }[band]
    bootstrap_range, production_range, animals_range, ramp_one_days, ramp_two_days = settings
    production = rng.randint(*production_range)
    quadrants = max(1, min(4, math.ceil(production / 25)))
    # Preserve each selected V4 parent as a prior, but perturb crop composition.
    prior = [max(0.15, getattr(parent, f"{crop}_plots") + rng.uniform(-2.0, 2.0)) for crop in CROPS]
    crop_values = distribute(production, prior)
    total_animals = rng.randint(*animals_range)
    cow_share = rng.uniform(0.55, 0.90)
    sheep_share = rng.uniform(0.0, min(0.30, 1.0 - cow_share))
    cow = min(12, round(total_animals * cow_share))
    sheep = min(12, round(total_animals * sheep_share))
    geese = min(12, max(0, total_animals - cow - sheep))
    # Bounds repair caps species independently; retain remaining capacity in cows.
    if cow + sheep + geese < total_animals:
        cow = min(12, cow + total_animals - cow - sheep - geese)
    base = replace(
        parent,
        **{f"{crop}_plots": crop_values[index] for index, crop in enumerate(CROPS)},
        target_cows=cow, target_sheep=sheep, target_geese=geese,
        target_quadrants=quadrants,
        land_purchase_start_day=rng.randint(1, 5), land_purchase_last_day=rng.randint(12, 20),
        minimum_cash_after_land=rng.randrange(0, 2001, 250), seed_budget_after_purchase=rng.randrange(0, 1501, 250),
        animal_purchase_start_day=rng.randint(0, 2), animal_purchase_last_day=rng.randint(10, 16),
        animal_max_daily_purchase=rng.randint(2, 8), max_hands=rng.randint(6, 14),
        operating_cash_reserve=rng.randrange(0, 1501, 250), liquidate_day=rng.randint(25, 28),
        executor_profile="E2_transport_chain",
    )
    bootstrap = min(production, rng.randint(*bootstrap_range))
    ramp_one = min(total_animals, rng.randint(0, max(1, total_animals // 3)))
    ramp_two = min(total_animals, rng.randint(max(ramp_one, total_animals // 2), total_animals))
    return repair_staged_capacity_v5(StagedCapacityGenomeV5(
        base=base, bootstrap_crop_target=bootstrap, production_crop_target=production,
        bootstrap_crop_deadline_day=rng.randint(2, 4), animal_ramp_1_target=ramp_one,
        animal_ramp_1_deadline_day=rng.randint(*ramp_one_days), animal_ramp_2_target=ramp_two,
        animal_ramp_2_deadline_day=rng.randint(*ramp_two_days), minimum_cash_for_next_ramp=rng.randrange(0, 2001, 250),
    ))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("v4_dataset", type=Path)
    parser.add_argument("--count", type=int, default=600)
    parser.add_argument("--seed", type=int, default=51000)
    parser.add_argument(
        "--allocation", choices=("uniform", "smoke_informed"), default="smoke_informed",
        help="Smoke-informed keeps failure controls while emphasizing viable bands.",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.count < 50:
        parser.error("count must be at least 50")
    source = json.loads(args.v4_dataset.read_text(encoding="utf-8"))
    parents = [unified_genome_v2_from_dict(row["genome"]) for row in sorted(source["rows"], key=lambda row: float(row["risk_adjusted_score"]), reverse=True)[:80]]
    if not parents:
        raise ValueError("V4 aggregate has no parents")
    rng, rows, seen = random.Random(args.seed), [], set()
    bands = ("under_capacity", "conservative", "medium", "high_staged", "over_capacity")
    weights = (
        {band: 1.0 / len(bands) for band in bands}
        if args.allocation == "uniform"
        else {"under_capacity": 0.15, "conservative": 0.30, "medium": 0.25, "high_staged": 0.15, "over_capacity": 0.15}
    )
    quotas = {band: int(args.count * weights[band]) for band in bands}
    remaining = args.count - sum(quotas.values())
    for band in sorted(bands, key=lambda item: (args.count * weights[item]) % 1, reverse=True)[:remaining]:
        quotas[band] += 1
    for band in bands:
        while sum(1 for row in rows if row["capacity_band"] == band) < quotas[band]:
            genome = make_candidate(rng.choice(parents), band, rng)
            serialized = staged_genome_v5_dict(genome)
            key = json.dumps(serialized, sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            rows.append({"genome_id": len(rows), "source_arm": "v5_self_generated", "capacity_band": band, "genome": serialized})
    payload = {
        "kind": "staged_capacity_v5_population", "schema_version": "staged_capacity_v5",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "seed": args.seed,
        "source_v4_dataset": str(args.v4_dataset.resolve()), "fixed_executor": "E2_transport_chain",
        "allocation": args.allocation, "capacity_band_quotas": quotas, "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "rows": len(rows), "quotas": quotas}))


if __name__ == "__main__":
    main()
