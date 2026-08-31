"""Generate V3 candidates after held-out champion revalidation has passed."""

import argparse
import json
import random
import sys
from dataclasses import asdict, fields, replace
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_own_score_surrogate import predict, predict_regression_ensemble
from farm_agent.unified_genome_v2 import (
    UnifiedPolicyGenomeV2,
    mutate_unified_genome_v2,
    random_unified_genome_v2,
    repair_unified_genome_v2,
    unified_genome_v2_from_dict,
)


def crossover(first: UnifiedPolicyGenomeV2, second: UnifiedPolicyGenomeV2, rng: random.Random) -> UnifiedPolicyGenomeV2:
    values = {field.name: rng.choice((getattr(first, field.name), getattr(second, field.name))) for field in fields(UnifiedPolicyGenomeV2)}
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("revalidation_dataset", type=Path)
    parser.add_argument("ensemble", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate-count", type=int, default=15000)
    parser.add_argument("--selected-count", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=46000)
    args = parser.parse_args()
    if args.candidate_count < args.selected_count or args.selected_count < 100:
        parser.error("candidate-count must be >= selected-count >= 100")

    dataset = json.loads(args.revalidation_dataset.read_text(encoding="utf-8"))
    if dataset.get("minimum_seeds_per_genome", 0) < 12:
        raise ValueError("V3 candidate generation requires the 12-seed revalidation aggregate")
    rows = sorted(dataset["rows"], key=lambda row: float(row["risk_adjusted_score"]), reverse=True)
    if len(rows) < 10:
        raise ValueError("at least 10 revalidated strategies are required")
    ensemble = json.loads(args.ensemble.read_text(encoding="utf-8"))
    models = ensemble["regression_ensemble"]
    classifier = ensemble["base_models"]["classifier"]
    rng = random.Random(args.seed)
    stable_bank = [unified_genome_v2_from_dict(row["genome"]) for row in rows[:10]]
    diverse_bank = [unified_genome_v2_from_dict(row["genome"]) for row in rows[:20]]

    candidates, seen = [], set()
    local_end = int(args.candidate_count * 0.45)
    cross_end = local_end + int(args.candidate_count * 0.30)
    uncertainty_end = cross_end + int(args.candidate_count * 0.15)

    def add(genome: UnifiedPolicyGenomeV2, arm: str) -> None:
        genome = replace(repair_unified_genome_v2(genome), executor_profile="E2_transport_chain")
        if genome in seen or len(candidates) >= args.candidate_count:
            return
        seen.add(genome)
        value = asdict(genome)
        predicted_mean, predicted_std = predict_regression_ensemble(models, value)
        candidates.append({
            "candidate_id": len(candidates),
            "source_arm": arm,
            "genome": value,
            "predicted_mean_cash": predicted_mean,
            "predicted_uncertainty_cash": predicted_std,
            "predicted_top_quartile_probability": predict(classifier, value),
        })

    while len(candidates) < local_end:
        add(mutate_unified_genome_v2(rng.choice(stable_bank), rng, rng.choice((0.03, 0.05, 0.08, 0.12))), "v3_stable_local")
    while len(candidates) < cross_end:
        child = crossover(rng.choice(stable_bank), rng.choice(diverse_bank), rng)
        add(mutate_unified_genome_v2(child, rng, rng.choice((0.02, 0.04, 0.07))), "v3_stable_cross")
    while len(candidates) < uncertainty_end:
        parent = rng.choice(diverse_bank)
        add(mutate_unified_genome_v2(parent, rng, rng.choice((0.15, 0.22, 0.30))), "v3_uncertainty_probe")
    while len(candidates) < args.candidate_count:
        add(random_unified_genome_v2(rng), "v3_target_random")

    selected, used = [], set()
    quotas = {
        "v3_stable_local": int(args.selected_count * 0.45),
        "v3_stable_cross": int(args.selected_count * 0.25),
        "v3_uncertainty_probe": int(args.selected_count * 0.20),
        "v3_target_random": args.selected_count - int(args.selected_count * 0.45) - int(args.selected_count * 0.25) - int(args.selected_count * 0.20),
    }
    mean_floor = float(np.quantile([row["predicted_mean_cash"] for row in candidates], 0.60))
    for arm, quota in quotas.items():
        pool = [row for row in candidates if row["source_arm"] == arm]
        if arm == "v3_uncertainty_probe":
            pool = [row for row in pool if row["predicted_mean_cash"] >= mean_floor]
            pool.sort(key=lambda row: row["predicted_uncertainty_cash"], reverse=True)
        elif arm == "v3_target_random":
            rng.shuffle(pool)
        else:
            pool.sort(key=lambda row: row["predicted_mean_cash"], reverse=True)
        for row in pool[:quota]:
            selected.append(row)
            used.add(row["candidate_id"])
    if len(selected) < args.selected_count:
        remainder = sorted((row for row in candidates if row["candidate_id"] not in used), key=lambda row: row["predicted_mean_cash"], reverse=True)
        selected.extend(remainder[:args.selected_count - len(selected)])
    for genome_id, row in enumerate(selected):
        row["genome_id"] = genome_id
        del row["candidate_id"]

    payload = {
        "kind": "v3_uncertainty_aware_eto_population",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "seed": args.seed,
        "revalidation_dataset": str(args.revalidation_dataset.resolve()),
        "ensemble": str(args.ensemble.resolve()),
        "candidate_count": len(candidates),
        "selected_count": len(selected),
        "fixed_executor": "E2_transport_chain",
        "selection_quotas": quotas,
        "uncertainty_rule": "top ensemble standard deviation above 60th-percentile predicted cash floor",
        "rows": selected,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "selected": len(selected), "quotas": quotas}, indent=2))


if __name__ == "__main__":
    main()
