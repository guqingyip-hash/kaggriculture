"""Explain where the daily analytical selector loses to baseline_v5.

This script is analysis-only. It reads Gate 2 counterfactual rows and compares
the plan selected by ``total_score`` with the fixed ``baseline_v5`` candidate
at the *same* decision point. It never evaluates a policy by mixing unrelated
seeds, opponents, seats, or decision days.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any, Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def decision_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row["seed"],
        row["opponent"],
        row["seat"],
        row["day"],
    )


def plan_return(row: dict[str, Any]) -> float:
    return float(row["counterfactual_return_from_state"])


def select_total(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return max(rows, key=lambda row: float(row["candidate"]["total_score"]))


def select_baseline(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return next(
        row for row in rows if row["candidate"]["name"] == "baseline_v5"
    )


def loss_records(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return one comparable selector/baseline record per decision point."""
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[decision_key(row)].append(row)

    records = []
    for key, group in grouped.items():
        selected = select_total(group)
        baseline = select_baseline(group)
        oracle = max(group, key=plan_return)
        selected_return = plan_return(selected)
        baseline_return = plan_return(baseline)
        record = {
            "seed": selected["seed"],
            "opponent": selected["opponent"],
            "seat": selected["seat"],
            "day": selected["day"],
            "strict_partition": selected["strict_partition"],
            "town_signature": selected.get("final_town_signature", ""),
            "selected_plan": selected["candidate"]["name"],
            "baseline_plan": baseline["candidate"]["name"],
            "oracle_plan": oracle["candidate"]["name"],
            "selected_return": selected_return,
            "baseline_return": baseline_return,
            "oracle_return": plan_return(oracle),
            # Positive means the selector lost value relative to baseline.
            "loss_vs_baseline": baseline_return - selected_return,
            "selector_regret": plan_return(oracle) - selected_return,
            "baseline_regret": plan_return(oracle) - baseline_return,
            "selected_total_score": float(selected["candidate"]["total_score"]),
            "baseline_total_score": float(baseline["candidate"]["total_score"]),
            "selected_reasons": selected["candidate"].get("reasons", []),
            "oracle_reasons": oracle["candidate"].get("reasons", []),
        }
        records.append(record)
    return sorted(
        records,
        key=lambda record: (
            -record["loss_vs_baseline"],
            record["opponent"],
            record["seed"],
            record["seat"],
            record["day"],
        ),
    )


def summarize(records: Iterable[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    """Group loss records by one context field without averaging raw rows."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        groups[str(record[field])].append(record)
    result = []
    for value, group in sorted(groups.items()):
        losses = [float(record["loss_vs_baseline"]) for record in group]
        result.append({
            field: value,
            "decision_points": len(group),
            "mean_loss_vs_baseline": mean(losses),
            "total_loss_vs_baseline": sum(losses),
            "loss_rate": sum(loss > 0 for loss in losses) / len(losses),
            "mean_selector_regret": mean(
                float(record["selector_regret"]) for record in group
            ),
        })
    return result


def build_report(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    records = loss_records(rows)
    losses = [float(record["loss_vs_baseline"]) for record in records]
    return {
        "semantics": (
            "Counterfactual commit-plan returns. This diagnoses daily plan "
            "selection versus a fixed plan; it is not a direct online "
            "leaderboard result."
        ),
        "decision_points": len(records),
        "selector_worse_than_baseline_points": sum(loss > 0 for loss in losses),
        "selector_better_than_baseline_points": sum(loss < 0 for loss in losses),
        "mean_loss_vs_baseline": mean(losses) if losses else None,
        "by_day": summarize(records, "day"),
        "by_opponent": summarize(records, "opponent"),
        "by_seat": summarize(records, "seat"),
        "by_partition": summarize(records, "strict_partition"),
        "by_selected_plan": summarize(records, "selected_plan"),
        "largest_loss_events": records[:20],
    }


def load_rows(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build_report(load_rows(args.dataset))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Report saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
