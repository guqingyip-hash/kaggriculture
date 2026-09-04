"""Audit and freeze the complete V3 outer-030 baseline before V4 rollout."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT / "runs/optimization_agent_v3_1")
    parser.add_argument("--output", type=Path, default=ROOT / "reports/v3_outer030_baseline_manifest.json")
    args = parser.parse_args()
    outer = args.root / "outer_030"
    macro_state = json.loads((outer / "macro/loop_state.json").read_text(encoding="utf-8"))
    execution_state = json.loads((outer / "execution/loop_state.json").read_text(encoding="utf-8"))
    audit = outer / "joint_audit/joint_audit_report.json"
    incumbent = outer / "execution/execution_incumbent.json"
    if macro_state.get("status") != "completed" or len(macro_state.get("completed", [])) != 5:
        raise RuntimeError("outer 030 macro block is incomplete")
    if execution_state.get("status") != "completed" or len(execution_state.get("completed", [])) != 5:
        raise RuntimeError("outer 030 execution block is incomplete")
    if not audit.exists() or not incumbent.exists():
        raise RuntimeError("outer 030 final audit/incumbent is missing")
    labels = sorted(outer.rglob("*_labels.jsonl"))
    label_rows = 0
    errors = 0
    artifacts = {}
    for path in labels:
        artifacts[str(path.relative_to(ROOT))] = digest(path)
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line); label_rows += 1; errors += int(row.get("agent_error_turns", 0))
    if errors:
        raise RuntimeError("outer 030 contains Agent-error labels")
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    manifest = {
        "schema": "v3_outer030_frozen_baseline_v1", "outer": 30,
        "git_head": revision, "working_tree_was_dirty": bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()),
        "label_files": len(labels), "label_rows": label_rows, "agent_error_turns": errors,
        "macro_panels": str((outer / "macro/cycle_004/macro_panels.json").resolve()),
        "execution_incumbent": str(incumbent.resolve()), "joint_audit": str(audit.resolve()),
        "artifact_sha256": artifacts,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
