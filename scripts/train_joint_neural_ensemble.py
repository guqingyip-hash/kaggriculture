"""Train a frozen-data deep ensemble of joint Kaggriculture surrogates.

Each member has a different random initialization but exactly the same
policy-group split and outer-cycle cutoff.  This is the first uncertainty
baseline: prediction disagreement will later be used only for shadow ranking,
never as a replacement for real rollout evidence.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def last_completed_outer(runs_root: Path) -> int:
    completed: list[int] = []
    for directory in runs_root.glob("outer_*"):
        try:
            index = int(directory.name.removeprefix("outer_"))
        except ValueError:
            continue
        if (directory / "joint_audit" / "joint_audit_report.json").exists():
            completed.append(index)
    if not completed:
        raise ValueError("no completed outer cycles available for a frozen ensemble")
    return max(completed)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("runs_root", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--members", type=int, default=5)
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch-size", type=int, default=2048)
    parser.add_argument("--max-pairs", type=int, default=60000)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="cuda")
    parser.add_argument("--maximum-outer", type=int, default=None)
    parser.add_argument("--base-seed", type=int, default=20261000)
    args = parser.parse_args()
    if args.members < 2:
        parser.error("an uncertainty ensemble needs at least two members")
    cutoff = args.maximum_outer if args.maximum_outer is not None else last_completed_outer(args.runs_root)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    trainer = ROOT / "scripts" / "train_joint_neural_surrogate.py"
    members: list[dict[str, Any]] = []
    for index in range(args.members):
        output = args.output_dir / f"member_{index:02d}"
        report_path = output / "report.json"
        if not report_path.exists():
            command = [
                sys.executable, str(trainer), str(args.runs_root), "--output-dir", str(output),
                "--epochs", str(args.epochs), "--batch-size", str(args.batch_size),
                "--max-pairs", str(args.max_pairs), "--device", args.device,
                "--maximum-outer", str(cutoff), "--seed", str(args.base_seed + index),
            ]
            subprocess.run(command, cwd=ROOT, check=True)
        report = read_json(report_path)
        members.append({
            "member": index, "seed": report["seed"], "report": str(report_path.resolve()),
            "heldout_test": report["heldout_test"], "best_validation_mae": report["best_validation_mae"],
        })
    summary = {
        "schema": "joint_neural_surrogate_v1_seed_ensemble",
        "members": members, "member_count": len(members), "maximum_outer": cutoff,
        "data_contract": "identical completed-outer cutoff and policy-group split; differing initialization seeds",
        "usage": "shadow uncertainty baseline only; real rollout remains the promotion authority",
    }
    (args.output_dir / "ensemble_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output_dir.resolve()), "maximum_outer": cutoff, "members": len(members)}))


if __name__ == "__main__":
    main()
