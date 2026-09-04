"""Select a reproducible V3.1 execution incumbent from completed labels only."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean, pstdev


def fingerprint(genome: dict) -> str:
    return hashlib.sha256(json.dumps(genome, sort_keys=True).encode()).hexdigest()[:16]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("runs_root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minimum-rollouts", type=int, default=20)
    args = parser.parse_args()
    grouped: dict[str, list[dict]] = defaultdict(list)
    included: list[str] = []
    root_state_path = args.runs_root / "loop_state.json"
    root_completed = {
        int(row["iteration"]): int(row["labels"])
        for row in json.loads(root_state_path.read_text(encoding="utf-8")).get("completed", [])
    } if root_state_path.exists() else {}
    for cycle in sorted(path for path in args.runs_root.iterdir() if path.is_dir() and path.name.startswith("cycle_")):
        state_path = cycle / "cycle_state.json"
        cycle_number = int(cycle.name.split("_")[-1])
        is_complete = (
            state_path.exists() and json.loads(state_path.read_text(encoding="utf-8")).get("status") == "completed"
        ) or cycle_number in root_completed
        if not is_complete:
            continue
        label_paths = list(cycle.glob("*_labels.jsonl"))
        observed_rows = sum(sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip()) for path in label_paths)
        if cycle_number in root_completed and observed_rows != root_completed[cycle_number]:
            continue
        included.append(cycle.name)
        for labels in label_paths:
            for line in labels.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    if row.get("label_schema") == "execution_v3_rollout_v1" and not int(row.get("agent_error_turns", 0)):
                        grouped[fingerprint(row["execution_genome"])].append(row)
    candidates = []
    for key, rows in grouped.items():
        if len(rows) < args.minimum_rollouts:
            continue
        scores = [float(row["final_score"]) for row in rows]
        candidates.append({
            "execution_hash": key, "execution_genome": rows[0]["execution_genome"],
            "rollouts": len(rows), "mean_final_score": mean(scores),
            "p10_final_score": sorted(scores)[max(0, int(.1 * (len(scores) - 1)))],
            "score_stddev": pstdev(scores) if len(scores) > 1 else 0.0,
            "risk_adjusted_score": mean(scores) - (pstdev(scores) if len(scores) > 1 else 0.0),
        })
    if not candidates:
        raise ValueError("no complete zero-error execution candidate meets minimum-rollouts")
    candidates.sort(key=lambda row: (row["risk_adjusted_score"], row["p10_final_score"]), reverse=True)
    best = candidates[0]
    artifact = {
        "schema": "execution_v3_1_incumbent_v1", "incumbent_id": "E1",
        "immutable_for_macro_blocks": True,
        "selection": {"completed_cycles": included, "minimum_rollouts": args.minimum_rollouts,
                      "selection_rule": "maximise mean-final-score minus population-standard-deviation; p10 tie-break",
                      **{key: best[key] for key in ("execution_hash", "rollouts", "mean_final_score", "p10_final_score", "score_stddev", "risk_adjusted_score")}},
        "execution_genome": best["execution_genome"],
        "alternatives": [{key: row[key] for key in ("execution_hash", "rollouts", "mean_final_score", "p10_final_score", "risk_adjusted_score")} for row in candidates[:5]],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "included_cycles": included, "winner": artifact["selection"]}))


if __name__ == "__main__":
    main()
