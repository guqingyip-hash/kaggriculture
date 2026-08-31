"""Refresh the shared, machine-readable Research State from completed artifacts."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def count_lines(path: Path) -> int:
    return len([line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]) if path.exists() else 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "docs/RESEARCH_STATE.json")
    args = parser.parse_args()
    root = ROOT / "runs/compiled_own_score"
    state = {
        "schema": "research_state_v1",
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "active_domain": {
            "policy_schema": "unified_v2",
            "strategy_compiler": "compiler_v1",
            "executor": "E2_transport_chain",
            "objective": "own_cash_v1",
        },
        "rounds": {
            "v3": {
                "labels": str((root / "v3_long_labels_46000.jsonl").resolve()),
                "episodes": count_lines(root / "v3_long_labels_46000.jsonl"),
                "status": "complete" if count_lines(root / "v3_long_labels_46000.jsonl") == 8000 else "incomplete",
            },
            "v4": {
                "labels": str((root / "v4_long_labels_47000.jsonl").resolve()),
                "episodes": count_lines(root / "v4_long_labels_47000.jsonl"),
                "expected_episodes": 6000,
                "status": "complete" if count_lines(root / "v4_long_labels_47000.jsonl") == 6000 else "running_or_resumable",
            },
        },
        "artifacts": {
            "macro_surrogate": str((ROOT / "runs/models/compiled_own_score_surrogate_combined_43000_44000_46000.json").resolve()),
            "uncertainty_ensemble": str((ROOT / "runs/models/compiled_own_score_ensemble_43000_44000_46000.json").resolve()),
            "execution_protocol": str((ROOT / "docs/EXECUTION_RESEARCH_PROTOCOL.md").resolve()),
        },
        "next_gate": "aggregate V4, then execute matched Policy x Executor experiment with factual traces",
        "negative_transfer_memory": [
            "always_finish_transport: rejected as a generic mechanism; may only return with narrower context and controls"
        ],
        "guardrails": [
            "Do not train a complete surrogate across incompatible domain keys.",
            "Do not promote an execution profile from non-PASS rate alone.",
            "Do not run joint Policy x Execution EA before matched residual data exists.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "v4_episodes": state["rounds"]["v4"]["episodes"]}))


if __name__ == "__main__":
    main()
