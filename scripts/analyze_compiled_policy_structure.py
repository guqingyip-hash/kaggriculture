"""Describe parameter patterns shared by robust high-cash strategies."""

import argparse
import json
import sys
from collections import Counter
from dataclasses import fields
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.unified_genome_v2 import UnifiedPolicyGenomeV2


def summary(rows: list[dict]) -> dict:
    result = {}
    for field in fields(UnifiedPolicyGenomeV2):
        values = [row["genome"][field.name] for row in rows]
        if isinstance(values[0], bool) or isinstance(values[0], str):
            result[field.name] = dict(Counter(values))
        else:
            result[field.name] = {
                "mean": round(mean(float(value) for value in values), 3),
                "min": min(values),
                "max": max(values),
            }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--top-count", type=int, default=50)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.dataset.read_text(encoding="utf-8"))
    rows = payload["rows"]
    top = sorted(rows, key=lambda row: float(row["risk_adjusted_score"]), reverse=True)[:args.top_count]
    report = {
        "dataset": str(args.dataset.resolve()),
        "population_size": len(rows),
        "top_count": len(top),
        "selection_metric": "mean_score - score_stddev",
        "top_policy_ids": [row.get("policy_id", row.get("genome_id")) for row in top],
        "top_source_arms": dict(Counter(row.get("source_arm", "unknown") for row in top)),
        "all_population_parameters": summary(rows),
        "top_robust_parameters": summary(top),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "top_source_arms": report["top_source_arms"]}, indent=2))


if __name__ == "__main__":
    main()
