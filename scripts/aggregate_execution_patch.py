"""Aggregate a matched baseline/candidate execution patch experiment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean, pstdev


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path); parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) != int(manifest["expected_episodes"]):
        raise ValueError("incomplete execution patch labels")
    if any(row.get("label_schema") != "execution_matched_rollout_v1" for row in rows):
        raise ValueError("execution patch labels have mixed schema")
    if any(int(row.get("agent_error_turns", 0)) for row in rows):
        raise ValueError("execution patch labels contain agent errors")
    scores: dict[tuple[str, int], float] = {}
    for row in rows:
        key = (str(row["policy_id"]), int(row["seed"]))
        if key in scores:
            raise ValueError(f"duplicate episode: {key}")
        scores[key] = float(row["final_score"])
    deltas: list[float] = []
    for seed in manifest["seeds"]:
        baseline, candidate = ("baseline", int(seed)), ("candidate", int(seed))
        if baseline not in scores or candidate not in scores:
            raise ValueError(f"missing paired label at seed {seed}")
        deltas.append(scores[candidate] - scores[baseline])
    result = {
        "dataset_schema": "execution_patch_matched_aggregate_v1", "complete": True,
        "agent_error_turns": 0, "rollout_count": len(rows), "seeds": len(deltas),
        "changed_execution_fields": manifest["changed_execution_fields"],
        "baseline_mean_score": mean(scores[("baseline", int(seed))] for seed in manifest["seeds"]),
        "candidate_mean_score": mean(scores[("candidate", int(seed))] for seed in manifest["seeds"]),
        "mean_delta": mean(deltas), "worst_delta": min(deltas),
        "positive_delta_fraction": sum(delta > 0 for delta in deltas) / len(deltas),
        "delta_stddev": pstdev(deltas),
        "candidate_beats_baseline": mean(deltas) > 0 and min(deltas) >= 0,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True); args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "mean_delta": result["mean_delta"]}))


if __name__ == "__main__":
    main()
