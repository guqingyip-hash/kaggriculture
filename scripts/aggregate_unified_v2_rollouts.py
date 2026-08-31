"""Aggregate complete V2 rollout labels without mixing executor domains."""

from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean, pstdev


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minimum-seeds", type=int, default=2)
    args = parser.parse_args()
    records = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not records or any(row.get("policy_schema_version") != "unified_v2" for row in records):
        raise ValueError("labels must be homogeneous unified_v2 rows")
    compiler_versions = {str(row.get("strategy_compiler_version", "legacy_direct_policy")) for row in records}
    if len(compiler_versions) != 1:
        raise ValueError("refusing to aggregate labels from different strategy compiler versions")
    if any(int(row.get("agent_error_turns", 0)) for row in records):
        raise ValueError("refusing to aggregate labels with Agent errors")
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in records:
        grouped[json.dumps(row["genome"], sort_keys=True, separators=(",", ":"))].append(row)
    rows = []
    for key, group in grouped.items():
        seeds = sorted({int(row["seed"]) for row in group})
        if len(seeds) < args.minimum_seeds:
            raise ValueError(f"genome {group[0]['genome_id']} has only {len(seeds)} seeds")
        scores = [float(row["final_score"]) for row in group]
        margins = [float(row["score_difference"]) for row in group]
        rows.append({
            "policy_id": hashlib.sha256(key.encode()).hexdigest()[:16],
            "genome_id": int(group[0]["genome_id"]),
            "source_arm": str(group[0].get("source_arm", "unspecified")),
            "genome": group[0]["genome"],
            "opponents": sorted({str(row["opponent"]) for row in group}),
            "seed_count": len(seeds),
            "seed_scores": sorted(scores),
            "mean_score": mean(scores),
            "worst_seed_score": min(scores),
            "best_seed_score": max(scores),
            "score_stddev": pstdev(scores) if len(scores) > 1 else 0.0,
            "risk_adjusted_score": mean(scores) - (pstdev(scores) if len(scores) > 1 else 0.0),
            "mean_margin": mean(margins),
        })
    result = {
        "dataset_schema_version": "compiled_v2_own_score_aggregate_v1",
        "label_semantics": "unified V2 real-environment terminal score",
        "strategy_compiler_version": compiler_versions.pop(),
        "rollout_count": len(records),
        "genome_count": len(rows),
        "minimum_seeds_per_genome": args.minimum_seeds,
        "source_label_file": str(args.labels.resolve()),
        "rows": sorted(rows, key=lambda row: float(row["risk_adjusted_score"]), reverse=True),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "genomes": len(rows), "rollouts": len(records)}))


if __name__ == "__main__":
    main()
