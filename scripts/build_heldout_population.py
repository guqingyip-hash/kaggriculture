"""Turn the best real R2 aggregate row into an immutable held-out population."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.unified_genome_v2 import SCHEMA_VERSION


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("aggregate", type=Path); parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minimum-mean-score", type=float, required=True)
    args = parser.parse_args()
    aggregate = json.loads(args.aggregate.read_text(encoding="utf-8"))
    rows = aggregate.get("rows", [])
    if not rows:
        raise ValueError("aggregate contains no candidates")
    top = max(rows, key=lambda row: (float(row.get("risk_adjusted_score", row.get("mean_score", 0.0))), float(row.get("mean_score", 0.0))))
    if float(top.get("mean_score", 0.0)) <= args.minimum_mean_score:
        raise ValueError("no R2 candidate exceeded the audited incumbent")
    payload = {
        "kind": "unified_v2_heldout_candidate", "policy_schema_version": SCHEMA_VERSION,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "fixed_executor": top["genome"].get("executor_profile"), "size": 1,
        "source_aggregate": str(args.aggregate.resolve()), "promotion_basis": {
            "candidate_mean_score": float(top["mean_score"]), "incumbent_mean_score": args.minimum_mean_score,
        },
        "rows": [{"genome_id": 0, "island_id": "heldout", "source_arm": "r2_real_incumbent_beater", "generation": 2, "genome": top["genome"]}],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True); args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "policy_id": top.get("policy_id"), "mean_score": top["mean_score"]}))


if __name__ == "__main__":
    main()
