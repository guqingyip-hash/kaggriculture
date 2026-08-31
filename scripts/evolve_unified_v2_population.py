"""EA + V2 surrogate candidate generation for Macro R2."""

from __future__ import annotations

import argparse
from dataclasses import asdict, fields
import json
from pathlib import Path
import random
import sys
from collections import defaultdict

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.unified_genome_v2 import (
    UnifiedPolicyGenomeV2,
    mutate_unified_genome_v2,
    random_unified_genome_v2,
    repair_unified_genome_v2,
    unified_genome_v2_from_dict,
)
from farm_agent.unified_surrogate_v2 import predict


def crossover(first: UnifiedPolicyGenomeV2, second: UnifiedPolicyGenomeV2, rng: random.Random) -> UnifiedPolicyGenomeV2:
    values = {field.name: rng.choice((getattr(first, field.name), getattr(second, field.name))) for field in fields(UnifiedPolicyGenomeV2)}
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("surrogate", type=Path)
    parser.add_argument("--size", type=int, default=100)
    parser.add_argument("--elite-count", type=int, default=12)
    parser.add_argument("--seed", type=int, default=61000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.size < 2 or args.elite_count < 2:
        parser.error("size must be >= 2 and elite-count >= 2")
    grouped: dict[int, list[dict]] = defaultdict(list)
    for line in args.labels.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            grouped[int(row["genome_id"])].append(row)
    ranked = sorted(grouped.values(), key=lambda rows: sum(float(row["score_difference"]) for row in rows) / len(rows), reverse=True)
    elite_count = min(args.elite_count, args.size)
    elites = [unified_genome_v2_from_dict(rows[0]["genome"]) for rows in ranked[:elite_count]]
    if len(elites) < 2:
        raise ValueError("at least two labelled genomes are required")
    model = json.loads(args.surrogate.read_text(encoding="utf-8"))
    rng = random.Random(args.seed)
    candidates: list[tuple[UnifiedPolicyGenomeV2, str]] = [(elite, "elite") for elite in elites]
    while len(candidates) < args.size:
        arm = rng.choices(("local_mutation", "crossover", "random", "stress"), weights=(45, 25, 20, 10))[0]
        if arm == "local_mutation":
            genome = mutate_unified_genome_v2(rng.choice(elites), rng, rng.choice((0.04, 0.08, 0.14)))
        elif arm == "crossover":
            genome = mutate_unified_genome_v2(crossover(rng.choice(elites), rng.choice(elites), rng), rng, 0.06)
        elif arm == "stress":
            genome = mutate_unified_genome_v2(rng.choice(elites), rng, 0.30)
        else:
            genome = random_unified_genome_v2(rng)
        # Macro R2 holds the execution layer fixed.  This is the key causal
        # constraint separating this round from Execution R1.
        genome = repair_unified_genome_v2(genome.__class__(**{**asdict(genome), "executor_profile": "E2_transport_chain"}))
        candidates.append((genome, arm))
    rows = []
    for genome, arm in candidates:
        values = asdict(genome)
        margin = predict(model["regression"], values)
        win = predict(model["classifier"], values)
        rank = predict(model["ranker"], values)
        rows.append({
            "genome_id": len(rows), "source_arm": f"macro_r2_{arm}", "genome": values,
            "predicted_margin": round(float(margin), 4),
            "predicted_win_probability": round(float(win), 6),
            "predicted_rank": round(float(rank), 6),
            "surrogate_score": round(float(margin + 10000.0 * (win - 0.5) + 100.0 * rank), 4),
        })
    rows.sort(key=lambda row: row["surrogate_score"], reverse=True)
    for index, row in enumerate(rows):
        row["genome_id"] = index
    payload = {
        "kind": "unified_v2_macro_r2_ea_surrogate_population",
        "policy_schema_version": "unified_v2",
        "size": len(rows), "elite_count": len(elites), "seed": args.seed,
        "fixed_executor": "E2_transport_chain", "surrogate": str(args.surrogate.resolve()),
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "rows": len(rows), "top": rows[:3]}, indent=2))


if __name__ == "__main__":
    main()
