"""Freeze the strongest distinct policies for unseen-seed V3-0 revalidation."""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path


def key(genome: dict) -> str:
    return hashlib.sha256(json.dumps(genome, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("datasets", type=Path, nargs="+")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    candidates = []
    for dataset_path in args.datasets:
        payload = json.loads(dataset_path.read_text(encoding="utf-8"))
        candidates.extend(payload["rows"])
    candidates.sort(key=lambda row: float(row["risk_adjusted_score"]), reverse=True)
    selected, seen = [], set()
    for row in candidates:
        policy_id = key(row["genome"])
        if policy_id in seen:
            continue
        seen.add(policy_id)
        selected.append({
            "genome_id": len(selected),
            "source_arm": f"v3_revalidation__{row.get('source_arm', 'unknown')}",
            "original_policy_id": row.get("policy_id", policy_id),
            "original_genome_id": row.get("genome_id"),
            "prior_mean_score": row["mean_score"],
            "prior_risk_adjusted_score": row["risk_adjusted_score"],
            "genome": row["genome"],
        })
        if len(selected) == args.count:
            break
    if len(selected) != args.count:
        raise ValueError(f"only found {len(selected)} distinct policies")
    payload = {
        "kind": "v3_held_out_champion_revalidation",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "selection_metric": "prior mean_score - prior score_stddev",
        "rows": selected,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "policies": len(selected)}, indent=2))


if __name__ == "__main__":
    main()
