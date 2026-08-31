"""Audit that a two-loop cycle actually produced the promised artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


EXPECTED_ROUNDS = ("macro_r1", "macro_r2", "execution_r1", "execution_r2")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    state = json.loads(args.state.read_text(encoding="utf-8"))
    manifest_path = args.state.parent / "cycle_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    completed = list(state.get("completed_rounds", []))
    missing = [name for name in EXPECTED_ROUNDS if name not in completed]
    aggregate_paths = [
        str(result.get("metadata", {}).get("aggregate_path"))
        for result in state.get("round_results", {}).values()
        if result.get("metadata", {}).get("aggregate_path")
    ]
    aggregate_rows = []
    for path in aggregate_paths:
        aggregate_rows.append(bool(Path(path).exists() and json.loads(Path(path).read_text(encoding="utf-8")).get("rows")))
    checks = {
        "state_schema": state.get("schema") == "two_loop_cycle_state_v1",
        "manifest_schema": manifest.get("schema") == "two_loop_cycle_manifest_v1",
        "round_order": completed == list(EXPECTED_ROUNDS),
        "all_rounds_completed": not missing,
        "fixed_executor_declared": manifest.get("fixed_executor_id") == "E2_transport_chain",
        "artifact_paths_present": all(Path(path).exists() for path in state.get("artifacts", {}).values()),
        "no_agent_errors": all(int(row.get("agent_error_turns", 0)) == 0 for row in state.get("round_results", {}).values()),
        "review_present": isinstance(state.get("review"), dict),
        "execution_aggregate_paths_present": len(aggregate_paths) >= 2 and all(Path(path).exists() for path in aggregate_paths),
        "execution_aggregates_nonempty": len(aggregate_rows) >= 2 and all(aggregate_rows),
    }
    report = {
        "audit_schema": "two_loop_cycle_audit_v1",
        "state": str(args.state.resolve()),
        "manifest": str(manifest_path.resolve()),
        "checks": checks,
        "missing_rounds": missing,
        "status": "pass" if all(checks.values()) else "fail",
        "note": "This audit verifies control-plane execution and artifact presence; it does not prove strategy quality.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if report["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
