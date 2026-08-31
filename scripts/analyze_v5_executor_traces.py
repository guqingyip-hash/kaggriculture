"""Compare matched executor traces without claiming unrecorded completion metrics."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean


CHECKPOINTS = (5, 10, 15, 20, 25, 29)


def _cash_by_day(trace: dict) -> dict[int, float]:
    return {int(row["day"]): float(row["cash"]) for row in trace["daily_assets"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("traces", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("--baseline", default="E2_transport_chain")
    parser.add_argument("--candidate", default="E5_value_gated_chain")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    traces = [json.loads(line) for line in args.traces.read_text(encoding="utf-8").splitlines() if line.strip()]
    labels = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    trace_index = {(row["policy_id"], row["executor_profile"], int(row["seed"])): row for row in traces}
    label_index = {(row["policy_id"], row["executor_profile"], int(row["seed"])): row for row in labels}
    keys = sorted({(policy, seed) for policy, profile, seed in trace_index if profile == args.baseline})
    pairs = []
    for policy_id, seed in keys:
        base_key = (policy_id, args.baseline, seed)
        candidate_key = (policy_id, args.candidate, seed)
        if candidate_key not in trace_index or candidate_key not in label_index:
            raise ValueError(f"missing matched trace for {candidate_key}")
        base, candidate = trace_index[base_key], trace_index[candidate_key]
        base_cash, candidate_cash = _cash_by_day(base), _cash_by_day(candidate)
        pairs.append({
            "policy_id": policy_id,
            "seed": seed,
            "final_delta": float(label_index[candidate_key]["final_score"]) - float(label_index[base_key]["final_score"]),
            "cash_deltas": {str(day): candidate_cash[day] - base_cash[day] for day in CHECKPOINTS},
            "task_delta": {
                key: int(candidate["scheduler_decisions"]["assigned_task_kinds"].get(key, 0)) - int(base["scheduler_decisions"]["assigned_task_kinds"].get(key, 0))
                for key in sorted(set(base["scheduler_decisions"]["assigned_task_kinds"]) | set(candidate["scheduler_decisions"]["assigned_task_kinds"]))
            },
            "operation_delta": {
                key: int(candidate["scheduler_decisions"]["emitted_operations"].get(key, 0)) - int(base["scheduler_decisions"]["emitted_operations"].get(key, 0))
                for key in sorted(set(base["scheduler_decisions"]["emitted_operations"]) | set(candidate["scheduler_decisions"]["emitted_operations"]))
            },
        })
    def averaged(field: str) -> dict[str, float]:
        names = sorted({name for row in pairs for name in row[field]})
        return {name: round(mean(float(row[field].get(name, 0)) for row in pairs), 3) for name in names}
    result = {
        "report_schema": "v5_executor_trace_comparison_v1",
        "baseline": args.baseline,
        "candidate": args.candidate,
        "pairs": len(pairs),
        "mean_final_delta": round(mean(row["final_delta"] for row in pairs), 3),
        "positive_fraction": round(sum(row["final_delta"] > 0 for row in pairs) / len(pairs), 4),
        "mean_cash_delta_by_checkpoint": averaged("cash_deltas"),
        "mean_assigned_task_delta": averaged("task_delta"),
        "mean_operation_delta": averaged("operation_delta"),
        "pair_rows": pairs,
        "limitations": "Task assignment and emitted-operation counts are scheduler facts, not direct proof of task completion or economic causality.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "pairs": len(pairs), "mean_final_delta": result["mean_final_delta"]}))


if __name__ == "__main__":
    main()
