"""Fit an execution surrogate from matched real rollouts.

The execution panel has a fixed macro genome and changes only the executor
profile.  The classifier target is explicitly a within-panel viability label
(score >= panel median), not a claim about beating an opponent.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.unified_surrogate_v2 import fit_bundle


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(raw) < 2 or any(row.get("label_schema") != "execution_matched_rollout_v1" for row in raw):
        raise ValueError("execution labels must be a non-empty homogeneous matched panel")
    if any(int(row.get("agent_error_turns", 0)) for row in raw):
        raise ValueError("execution surrogate refuses Agent-error labels")
    threshold = median(float(row["final_score"]) for row in raw)
    rows = []
    for row in raw:
        rows.append({
            "genome": row["genome"],
            "score_difference": float(row["final_score"]),
            "outcome": "win" if float(row["final_score"]) >= threshold else "loss",
            "opponent": "execution_panel",
            "seed": int(row["seed"]),
            "seat": 0,
        })
    artifact = fit_bundle(rows)
    artifact.update({
        "execution_surrogate_schema": "execution_profile_score_surrogate_v1",
        "label_semantics": "real matched own terminal score; classifier is above-panel-median viability",
        "source_labels": str(args.labels.resolve()),
        "viability_threshold": threshold,
    })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "labels": len(rows), "viability_threshold": threshold}))


if __name__ == "__main__":
    main()
