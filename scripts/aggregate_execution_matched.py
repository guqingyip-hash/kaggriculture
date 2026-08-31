"""Aggregate matched executor residuals without inventing trace metrics."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean, pstdev


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", default="E2_transport_chain")
    args = parser.parse_args()
    rows = [
        json.loads(line)
        for line in args.labels.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not rows or any(row.get("label_schema") != "execution_matched_rollout_v1" for row in rows):
        raise ValueError("labels must be homogeneous execution_matched_rollout_v1")
    if any(int(row.get("agent_error_turns", 0)) for row in rows):
        raise ValueError("refusing to aggregate rows with agent errors")

    scores: dict[tuple[str, str, int], float] = {}
    metadata: dict[str, dict] = {}
    for row in rows:
        key = (str(row["policy_id"]), str(row["executor_profile"]), int(row["seed"]))
        if key in scores:
            raise ValueError(f"duplicate matched episode: {key}")
        scores[key] = float(row["final_score"])
        metadata[str(row["policy_id"])] = row
    policy_seeds: dict[str, set[int]] = defaultdict(set)
    for policy_id, profile, seed in scores:
        if profile == args.baseline:
            policy_seeds[policy_id].add(seed)

    grouped: dict[tuple[str, str], list[tuple[float, float]]] = defaultdict(list)
    profiles = sorted({profile for _, profile, _ in scores})
    for policy_id, seeds in policy_seeds.items():
        for profile in profiles:
            for seed in sorted(seeds):
                baseline_key = (policy_id, args.baseline, seed)
                candidate_key = (policy_id, profile, seed)
                if candidate_key not in scores:
                    raise ValueError(f"missing matched candidate: {candidate_key}")
                grouped[(policy_id, profile)].append(
                    (scores[candidate_key], scores[candidate_key] - scores[baseline_key])
                )

    result_rows = []
    for (policy_id, profile), values in sorted(grouped.items()):
        raw = [value for value, _ in values]
        deltas = [delta for _, delta in values]
        result_rows.append({
            "policy_id": policy_id,
            "category": metadata[policy_id]["category"],
            "executor_profile": profile,
            "seeds": len(values),
            "mean_score": mean(raw),
            "worst_seed_score": min(raw),
            "score_stddev": pstdev(raw),
            "risk_adjusted_score": mean(raw) - pstdev(raw),
            "mean_delta_vs_e2": mean(deltas),
            "worst_delta_vs_e2": min(deltas),
            "positive_delta_fraction": sum(delta > 0 for delta in deltas) / len(deltas),
        })
    output = {
        "dataset_schema": "execution_matched_aggregate_v1",
        "baseline_executor": args.baseline,
        "rollout_count": len(rows),
        "rows": result_rows,
        "trace_metrics_status": "not_collected; do not infer execution quality from non-PASS rate",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "rows": len(result_rows)}))


if __name__ == "__main__":
    main()
