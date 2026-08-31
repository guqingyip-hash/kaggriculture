"""Aggregate a complete V5 executor panel and state a non-promotional verdict."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean, pstdev


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) != int(manifest["expected_episodes"]):
        raise ValueError(f"incomplete panel: got {len(rows)}, expected {manifest['expected_episodes']}")
    if any(row.get("label_schema") != "v5_execution_matched_rollout_v1" for row in rows):
        raise ValueError("mixed V5 execution label schema")
    if any(int(row.get("agent_error_turns", 0)) for row in rows):
        raise ValueError("V5 execution panel contains agent errors")
    expected = {job["episode_id"] for job in manifest["jobs"]}
    actual = {row["episode_id"] for row in rows}
    if expected != actual:
        raise ValueError("execution labels do not exactly match manifest")
    scores = {(row["policy_id"], row["executor_profile"], int(row["seed"])): float(row["final_score"]) for row in rows}
    baseline = manifest["baseline_executor"]
    by_profile: dict[str, list[float]] = defaultdict(list)
    by_role_profile: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in rows:
        delta = float(row["final_score"]) - scores[(row["policy_id"], baseline, int(row["seed"]))]
        by_profile[row["executor_profile"]].append(delta)
        by_role_profile[(row["role"], row["executor_profile"])].append(delta)
    profile_rows = []
    for profile in manifest["profiles"]:
        deltas = by_profile[profile]
        profile_rows.append({
            "executor_profile": profile,
            "episodes": len(deltas),
            "mean_delta_vs_e2": mean(deltas),
            "worst_delta_vs_e2": min(deltas),
            "delta_stddev": pstdev(deltas),
            "positive_delta_fraction": sum(delta > 0 for delta in deltas) / len(deltas),
            "roles_with_positive_mean": sum(mean(by_role_profile[(role, profile)]) > 0 for role in {row["role"] for row in rows}),
        })
    recommendations = [
        row["executor_profile"] for row in profile_rows
        if row["executor_profile"] != baseline
        and row["mean_delta_vs_e2"] > 0
        and row["positive_delta_fraction"] >= 0.60
        and row["roles_with_positive_mean"] >= 2
    ]
    result = {
        "report_schema": "v5_execution_handoff_report_v1",
        "manifest": str(args.manifest.resolve()),
        "labels": str(args.labels.resolve()),
        "baseline_executor": baseline,
        "episodes": len(rows),
        "agent_error_turns": 0,
        "profile_rows": profile_rows,
        "recommendations": recommendations,
        "decision": "promote_to_execution_parameter_search" if recommendations else "do_not_promote; inspect traces or retain E2",
        "automatic_promotion": False,
        "next_gate": "Human review is required before an execution-genome search; this panel only diagnoses profile-level evidence.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "recommendations": recommendations, "decision": result["decision"]}))


if __name__ == "__main__":
    main()
