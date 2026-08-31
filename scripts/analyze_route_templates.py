"""Extract interpretable temporal-route patterns from an aggregate dataset."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.route_contract import build_route_contract
from farm_agent.strategy_compiler import compile_strategy
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict


def signature(row: dict) -> tuple:
    strategy = compile_strategy(unified_genome_v2_from_dict(row["genome"]))
    contract = build_route_contract(strategy)
    return tuple((item.stage_name, item.day) for item in contract)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--top-count", type=int, default=50)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    rows = dataset.get("rows", [])
    if not rows:
        raise ValueError("dataset has no rows")
    ranked = sorted(rows, key=lambda row: float(row["risk_adjusted_score"]), reverse=True)
    top = ranked[:args.top_count]
    bottom = ranked[-args.top_count:]
    top_routes = []
    by_source: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        by_source[str(row.get("source_arm", "unknown"))].append(float(row["mean_score"]))
    for row in top:
        strategy = compile_strategy(unified_genome_v2_from_dict(row["genome"]))
        top_routes.append({
            "policy_id": row.get("policy_id", row.get("genome_id")),
            "genome_id": row.get("genome_id"),
            "source_arm": row.get("source_arm", "unknown"),
            "mean_score": row["mean_score"],
            "worst_seed_score": row["worst_seed_score"],
            "risk_adjusted_score": row["risk_adjusted_score"],
            "stage_boundaries": [
                {"name": stage.name, "min_day": stage.min_day, "max_day": stage.max_day}
                for stage in strategy.stages
            ],
            "route_contract": [asdict(item) for item in build_route_contract(strategy)],
        })
    def mean_field(items: list[dict], field: str) -> float:
        return round(sum(float(item["genome"][field]) for item in items) / len(items), 3)
    fields = (
        "target_cows", "target_sheep", "target_geese", "max_hands",
        "target_quadrants", "animal_purchase_start_day", "liquidate_day",
        "strawberry_plots", "melon_plots", "tomato_plots",
    )
    report = {
        "schema": "route_template_analysis_v1",
        "dataset": str(args.dataset.resolve()),
        "population": len(rows),
        "top_count": len(top),
        "ranking": "risk_adjusted_score",
        "source_mean_scores": {
            source: round(sum(scores) / len(scores), 2)
            for source, scores in sorted(by_source.items())
        },
        "top_minus_bottom_gene_means": {
            field: round(mean_field(top, field) - mean_field(bottom, field), 3)
            for field in fields
        },
        "top_stage_boundary_patterns": dict(Counter(map(str, (signature(row) for row in top)))),
        "top_routes": top_routes,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(args.output.resolve()),
        "top_count": len(top),
        "source_mean_scores": report["source_mean_scores"],
    }, indent=2))


if __name__ == "__main__":
    main()
