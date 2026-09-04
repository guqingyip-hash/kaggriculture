"""Select fixed high-level policy panels for execution-only experiments."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean, pstdev


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("episodes", type=Path)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--minimum-rollouts", type=int, default=4)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    grouped: dict[str, list[dict]] = defaultdict(list)
    for line in args.episodes.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("experiment_family") != "macro_phase" or int(row.get("agent_error_turns", 0)):
            continue
        grouped[str(row["genome_hash"])].append(row)
    panels = []
    for genome_hash, rows in grouped.items():
        if len(rows) < args.minimum_rollouts:
            continue
        scores = [float(row["final_score"]) for row in rows]
        panels.append({
            "macro_policy_id": f"macro_{genome_hash}",
            "genome": rows[0]["genome"],
            "source_arms": sorted({str(row.get("source_arm")) for row in rows}),
            "rollouts": len(rows),
            "mean_score": mean(scores),
            "p10_score": sorted(scores)[max(0, int(0.1 * (len(scores) - 1)))],
            "score_stddev": pstdev(scores) if len(scores) > 1 else 0.0,
        })
    panels.sort(key=lambda row: (row["mean_score"] - row["score_stddev"], row["p10_score"]), reverse=True)
    payload = {"schema": "execution_v3_macro_panels_v1", "panels": panels[:args.count]}
    if len(payload["panels"]) < 1:
        raise ValueError("no macro policy satisfies panel requirements")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "panels": len(payload["panels"])}))


if __name__ == "__main__":
    main()
