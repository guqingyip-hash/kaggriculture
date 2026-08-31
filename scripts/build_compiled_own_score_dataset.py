"""Aggregate compiled own-score rollouts into one robust label per Genome."""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, pstdev


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-seeds", type=int, default=4)
    parser.add_argument(
        "--required-seeds", type=int, nargs="+",
        help="Exact seed set required for each aggregate row (for an early-stopped run).",
    )
    parser.add_argument(
        "--allow-incomplete", action="store_true",
        help="Skip incomplete genomes instead of failing; records the exclusion in metadata.",
    )
    args = parser.parse_args()

    rollouts = []
    for labels_path in args.labels:
        rollouts.extend(
            json.loads(line)
            for line in labels_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    if not rollouts or any(row.get("policy_schema_version") != "compiled_v2_own_score" for row in rollouts):
        raise ValueError("labels must be non-empty, homogeneous compiled_v2_own_score rows")
    if any(row.get("agent_error_turns", 0) != 0 for row in rollouts):
        raise ValueError("refusing to train on rollouts containing agent errors")

    by_genome: dict[str, list[dict]] = defaultdict(list)
    for row in rollouts:
        key = json.dumps(row["genome"], sort_keys=True, separators=(",", ":"))
        by_genome[key].append(row)

    rows = []
    excluded_genomes: list[dict[str, object]] = []
    excluded_rollout_count = 0
    required_seed_set = set(args.required_seeds or [])
    if required_seed_set and len(required_seed_set) != args.expected_seeds:
        raise ValueError("required-seeds count must equal expected-seeds")
    for key, group in sorted(by_genome.items()):
        seed_rows: dict[int, list[dict]] = defaultdict(list)
        for row in group:
            seed_rows[int(row["seed"])].append(row)
        if any(len(items) != 1 for items in seed_rows.values()):
            raise ValueError("duplicate rollout for the same genome and seed")
        observed_seed_set = set(seed_rows)
        complete = (
            observed_seed_set == required_seed_set
            if required_seed_set
            else len(observed_seed_set) == args.expected_seeds
        )
        if not complete:
            detail = {
                "genome_id": group[0].get("genome_id"),
                "observed_seeds": sorted(observed_seed_set),
            }
            if not args.allow_incomplete:
                raise ValueError(f"Incomplete genome: {detail}")
            excluded_genomes.append(detail)
            excluded_rollout_count += len(group)
            continue
        scores = [float(row["final_score"]) for row in group]
        average = mean(scores)
        spread = pstdev(scores)
        source_arms = sorted({str(row.get("source_arm", "unspecified")) for row in group})
        rows.append({
            "policy_id": hashlib.sha256(key.encode("utf-8")).hexdigest()[:16],
            "genome_id": group[0]["genome_id"],
            "source_arm": source_arms[0] if len(source_arms) == 1 else "mixed_source",
            "source_arms": source_arms,
            "genome": group[0]["genome"],
            "seed_scores": sorted(scores),
            "mean_score": average,
            "worst_seed_score": min(scores),
            "best_seed_score": max(scores),
            "score_stddev": spread,
            "risk_adjusted_score": average - spread,
        })

    payload = {
        "dataset_schema_version": "compiled_v2_own_score_aggregate_v1",
        "label_semantics": "own terminal cash aggregated across fixed seeds",
        "rollout_count": len(rollouts),
        "genome_count": len(rows),
        "minimum_seeds_per_genome": args.expected_seeds,
        "required_seed_set": sorted(required_seed_set) if required_seed_set else None,
        "incomplete_policy_handling": "excluded" if args.allow_incomplete else "rejected",
        "excluded_incomplete_genomes": excluded_genomes,
        "excluded_incomplete_genome_count": len(excluded_genomes),
        "excluded_incomplete_rollout_count": excluded_rollout_count,
        "source_label_files": [str(path.resolve()) for path in args.labels],
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "genomes": len(rows), "rollouts": len(rollouts)}))


if __name__ == "__main__":
    main()
