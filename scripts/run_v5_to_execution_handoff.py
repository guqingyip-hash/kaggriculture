"""Run the gated V5 macro-to-executor handoff, then stop for human review.

This orchestrates immutable artifacts only.  It never edits an executor, never
promotes a profile into the submission agent, and never launches an EA search.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def call(*arguments: str) -> None:
    subprocess.run([sys.executable, *arguments], cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("--expected-macro-episodes", type=int, default=3000)
    parser.add_argument("--run-id", default="53000")
    args = parser.parse_args()
    run_id = args.run_id
    aggregate = Path("runs/staged_capacity_v5") / f"v5_long_aggregate_{run_id}.json"
    surrogate = Path("runs/models") / f"staged_capacity_v5_surrogate_{run_id}.json"
    manifest = Path("runs/manifests") / f"v5_execution_panel_{run_id}.json"
    execution_labels = Path("runs/staged_capacity_v5") / f"v5_execution_panel_labels_{run_id}.jsonl"
    trace_labels = Path("runs/staged_capacity_v5") / f"v5_execution_panel_traces_{run_id}.jsonl"
    report = Path("reports") / f"v5_execution_handoff_{run_id}.json"
    while True:
        rows = read_rows(args.labels)
        errors = sum(int(row.get("agent_error_turns", 0)) for row in rows)
        print(json.dumps({"event": "wait_macro", "rows": len(rows), "expected": args.expected_macro_episodes, "errors": errors}), flush=True)
        if errors or len(rows) > args.expected_macro_episodes:
            raise RuntimeError("macro data-quality gate failed")
        if len(rows) == args.expected_macro_episodes:
            break
        time.sleep(30)
    call("scripts/aggregate_staged_capacity_v5.py", str(args.labels), "--expected-seeds", "3", "--output", str(aggregate))
    call("scripts/train_staged_capacity_v5_surrogates.py", str(aggregate), "--members", "20", "--output", str(surrogate))
    call("scripts/build_v5_execution_matched_experiment.py", str(aggregate), "--output", str(manifest), "--seeds", "4")
    call("scripts/collect_v5_execution_matched.py", str(manifest), "--output", str(execution_labels), "--trace-output", str(trace_labels), "--resume")
    call("scripts/aggregate_v5_execution_matched.py", str(execution_labels), str(manifest), "--output", str(report))
    print(json.dumps({
        "event": "handoff_complete",
        "macro_aggregate": str(aggregate.resolve()),
        "macro_surrogate": str(surrogate.resolve()),
        "execution_manifest": str(manifest.resolve()),
        "execution_report": str(report.resolve()),
        "next_state": "await_human_review_before_execution_parameter_search",
    }), flush=True)


if __name__ == "__main__":
    main()
