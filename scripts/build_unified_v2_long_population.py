"""Build a broad, stratified V2 population for an overnight surrogate corpus."""

import argparse
import json
import random
import sys
from collections import defaultdict
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.unified_genome_v2 import (
    PRODUCTS, SCHEMA_VERSION, UnifiedPolicyGenomeV2, genome_dict_v2,
    migrate_v1_genome_to_v2, mutate_unified_genome_v2, random_unified_genome_v2,
)


def _top_v1_genomes(labels: Path, count: int) -> list[dict[str, object]]:
    grouped: dict[int, list[dict]] = defaultdict(list)
    for line in labels.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            grouped[int(row["genome_id"])].append(row)
    def row_score(row: dict) -> float:
        """Use the label's declared own-score field, with legacy fallback.

        Older competitive labels contain ``score_difference`` while the
        compiled own-score corpus intentionally contains only ``final_score``.
        Both are valid source corpora, but silently assuming one schema makes
        the V1 -> V2 migration fail before an experiment can start.
        """
        if "score_difference" in row:
            return float(row["score_difference"])
        if "final_score" in row:
            return float(row["final_score"])
        if "score" in row:
            return float(row["score"])
        raise KeyError("label has no score_difference, final_score, or score field")

    ranked = sorted(
        grouped.values(),
        key=lambda rows: sum(row_score(row) for row in rows) / len(rows),
        reverse=True,
    )
    return [rows[0]["genome"] for rows in ranked[:count]]


def _livestock_market_scaffold(rng: random.Random) -> UnifiedPolicyGenomeV2:
    genome = random_unified_genome_v2(rng)
    values = asdict(genome)
    values.update({
        "wheat_plots": rng.randint(12, 28),
        "tomato_plots": rng.randint(0, 10),
        "strawberry_plots": rng.randint(4, 18),
        "melon_plots": rng.randint(0, 12),
        "target_geese": rng.randint(0, 2),
        "target_cows": rng.randint(4, 10),
        "target_sheep": rng.randint(0, 5),
        "animal_purchase_start_day": rng.randint(3, 9),
        "animal_purchase_last_day": rng.randint(11, 18),
        "animal_max_daily_purchase": rng.randint(1, 3),
        "animal_min_cash_after_purchase": rng.randrange(1_000, 3_001, 250),
        "feed_reserve_days": rng.randint(2, 5),
        "operating_cash_reserve": rng.randrange(1_000, 3_001, 250),
        "executor_profile": rng.choice(("E2_transport_chain", "E3_quadrant_workload")),
        "milk_minimum_price_ratio": round(rng.uniform(0.7, 1.3), 2),
        "wool_minimum_price_ratio": round(rng.uniform(0.7, 1.3), 2),
        "strawberry_minimum_price_ratio": round(rng.uniform(0.5, 1.2), 2),
        "melon_minimum_price_ratio": round(rng.uniform(0.5, 1.2), 2),
    })
    return UnifiedPolicyGenomeV2(**values)


def _negative_control(rng: random.Random) -> UnifiedPolicyGenomeV2:
    genome = random_unified_genome_v2(rng)
    values = asdict(genome)
    values.update({
        "target_geese": 0, "target_cows": 0, "target_sheep": 0,
        "target_quadrants": 1, "max_hands": rng.randint(0, 2),
        "liquidate_day": 29, "shed_pressure_limit": 150,
        "executor_profile": "E0_local",
    })
    for product in PRODUCTS:
        values[f"{product.lower()}_minimum_price_ratio"] = round(rng.uniform(1.1, 1.5), 2)
    return UnifiedPolicyGenomeV2(**values)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--v1-labels", type=Path, required=True)
    parser.add_argument("--size", type=int, default=3500)
    parser.add_argument("--seed", type=int, default=42000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.size < 100:
        parser.error("--size must be at least 100")
    rng = random.Random(args.seed)
    source = [migrate_v1_genome_to_v2(values) for values in _top_v1_genomes(args.v1_labels, 100)]
    if not source:
        raise ValueError("no V1 source genomes found")
    quotas = {
        "transferred_elite": int(args.size * 0.10),
        "transferred_local_mutation": int(args.size * 0.25),
        "livestock_market_scaffold": int(args.size * 0.20),
        "random_exploration": int(args.size * 0.30),
    }
    quotas["negative_control"] = args.size - sum(quotas.values())
    rows: list[dict[str, object]] = []
    seen: set[UnifiedPolicyGenomeV2] = set()

    def add(genome: UnifiedPolicyGenomeV2, arm: str) -> None:
        if genome not in seen and len(rows) < args.size:
            seen.add(genome)
            rows.append({"genome_id": len(rows), "source_arm": arm, "genome": genome_dict_v2(genome)})

    for index in range(quotas["transferred_elite"]):
        add(source[index % len(source)], "transferred_elite")
    while sum(row["source_arm"] == "transferred_local_mutation" for row in rows) < quotas["transferred_local_mutation"]:
        add(mutate_unified_genome_v2(rng.choice(source), rng, rate=0.22), "transferred_local_mutation")
    while sum(row["source_arm"] == "livestock_market_scaffold" for row in rows) < quotas["livestock_market_scaffold"]:
        add(_livestock_market_scaffold(rng), "livestock_market_scaffold")
    while sum(row["source_arm"] == "random_exploration" for row in rows) < quotas["random_exploration"]:
        add(random_unified_genome_v2(rng), "random_exploration")
    while len(rows) < args.size:
        add(_negative_control(rng), "negative_control")
    payload = {
        "kind": "stratified_unified_v2_long_population",
        "policy_schema_version": SCHEMA_VERSION,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "seed": args.seed,
        "strata": quotas,
        "source_labels": str(args.v1_labels.resolve()),
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "count": len(rows), "strata": quotas}, indent=2))


if __name__ == "__main__":
    main()
