"""Strictly aggregate complete three-seed V5 staged-capacity labels."""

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
    parser.add_argument("--expected-seeds", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    records = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not records or any(row.get("policy_schema_version") != "compiled_v5_staged_capacity_own_score" for row in records):
        raise ValueError("labels must be non-empty V5 staged-capacity records")
    if any(int(row.get("agent_error_turns", 0)) for row in records):
        raise ValueError("refusing labels with agent errors")
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in records:
        grouped[json.dumps(row["genome"], sort_keys=True, separators=(",", ":"))].append(row)
    rows = []
    for key, group in sorted(grouped.items()):
        seeds = {int(row["seed"]) for row in group}
        if len(group) != args.expected_seeds or len(seeds) != args.expected_seeds:
            raise ValueError(f"incomplete or duplicated V5 genome {group[0]['genome_id']}: {sorted(seeds)}")
        scores = [float(row["final_score"]) for row in group]
        rows.append({"policy_id": hashlib.sha256(key.encode()).hexdigest()[:16], "genome_id": group[0]["genome_id"],
                     "source_arm": group[0]["source_arm"], "capacity_band": group[0]["capacity_band"], "genome": group[0]["genome"],
                     "seed_scores": sorted(scores), "mean_score": mean(scores), "worst_seed_score": min(scores),
                     "best_seed_score": max(scores), "score_stddev": pstdev(scores), "risk_adjusted_score": mean(scores)-pstdev(scores)})
    result = {"dataset_schema_version": "staged_capacity_v5_aggregate_v1", "label_semantics": "own terminal cash under fixed E2",
              "rollout_count": len(records), "genome_count": len(rows), "minimum_seeds_per_genome": args.expected_seeds,
              "source_label_file": str(args.labels.resolve()), "rows": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "genomes": len(rows), "rollouts": len(records)}))


if __name__ == "__main__":
    main()
