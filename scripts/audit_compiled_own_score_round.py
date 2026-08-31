"""Audit a completed own-score collection before it enters surrogate training."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, pstdev


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("--expected-genomes", type=int, required=True)
    parser.add_argument("--expected-seeds", type=int, default=4)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    records = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    groups: dict[int, list[dict]] = defaultdict(list)
    for row in records:
        groups[int(row["genome_id"])].append(row)
    complete = []
    for genome_id, rows in groups.items():
        if len(rows) == args.expected_seeds and len({int(row["seed"]) for row in rows}) == args.expected_seeds:
            scores = [float(row["final_score"]) for row in rows]
            complete.append({
                "genome_id": genome_id,
                "source_arm": rows[0].get("source_arm", "unspecified"),
                "mean_score": mean(scores),
                "worst_seed_score": min(scores),
                "score_stddev": pstdev(scores),
            })
    source_groups: dict[str, list[dict]] = defaultdict(list)
    for row in complete:
        source_groups[str(row["source_arm"])].append(row)
    report = {
        "records": len(records),
        "expected_records": args.expected_genomes * args.expected_seeds,
        "complete_genomes": len(complete),
        "expected_genomes": args.expected_genomes,
        "agent_error_turns": sum(int(row.get("agent_error_turns", 0)) for row in records),
        "source_arm_summary": [
            {
                "source_arm": arm,
                "genomes": len(rows),
                "mean_score": round(mean(row["mean_score"] for row in rows), 3),
                "mean_risk_adjusted_score": round(mean(row["mean_score"] - row["score_stddev"] for row in rows), 3),
                "best_mean_score": round(max(row["mean_score"] for row in rows), 3),
            }
            for arm, rows in sorted(source_groups.items())
        ],
        "top_10_stable": sorted(complete, key=lambda row: row["mean_score"] - row["score_stddev"], reverse=True)[:10],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
