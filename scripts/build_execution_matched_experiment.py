"""Build a deterministic Policy x Executor matched-experiment manifest.

This script performs no rollouts.  It selects a structurally representative
policy panel from an aggregated macro dataset and writes the exact matched
jobs that a later collector may execute.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.execution_genome import EXECUTION_SCHEMA_VERSION
from farm_agent.research_domain import ResearchDomainKey, file_sha256
from farm_agent.strategy_compiler import COMPILER_VERSION


PROFILES = (
    "E2_transport_chain",
    "E4_deadline_first",
    "E5_value_gated_chain",
    "E6_reservation_workload",
)
CATEGORIES = (
    "livestock",
    "crop_intensive",
    "labour_intensive",
    "land_expansion",
    "robust_low_variance",
)


def _category_score(row: dict, category: str) -> tuple[float, float, str]:
    genome = row["genome"]
    mean_score = float(row["mean_score"])
    policy_id = str(row["policy_id"])
    if category == "livestock":
        signal = 3 * genome["target_cows"] + 2 * genome["target_sheep"] + genome["target_geese"]
    elif category == "crop_intensive":
        signal = sum(genome[f"{crop}_plots"] for crop in ("wheat", "carrot", "tomato", "strawberry", "melon"))
    elif category == "labour_intensive":
        signal = genome["max_hands"] - 0.03 * genome["minimum_cash_after_hire"]
    elif category == "land_expansion":
        signal = 20 * genome["target_quadrants"] - genome["land_purchase_start_day"]
    elif category == "robust_low_variance":
        signal = float(row.get("risk_adjusted_score", mean_score - float(row.get("score_stddev", 0.0))))
    else:
        raise ValueError(category)
    # Structural signal leads; realized quality prevents choosing four broken
    # extremes. policy_id makes ties deterministic.
    return float(signal), mean_score, policy_id


def select_panel(rows: list[dict], per_category: int) -> list[dict]:
    selected: list[dict] = []
    used: set[str] = set()
    for category in CATEGORIES:
        ranked = sorted(rows, key=lambda row: _category_score(row, category), reverse=True)
        chosen = []
        for row in ranked:
            policy_id = str(row["policy_id"])
            if policy_id in used:
                continue
            chosen.append({**row, "execution_panel_category": category})
            used.add(policy_id)
            if len(chosen) == per_category:
                break
        if len(chosen) != per_category:
            raise ValueError(f"not enough distinct policies for {category}")
        selected.extend(chosen)
    return selected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("aggregate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--per-category", type=int, default=4)
    parser.add_argument("--seeds", type=int, default=8)
    parser.add_argument("--start-seed", type=int, default=50000)
    parser.add_argument(
        "--profiles",
        nargs="+",
        default=list(PROFILES),
        choices=PROFILES,
        help="Execution profiles to compare; E2 remains the required baseline.",
    )
    parser.add_argument(
        "--include-incumbent-review",
        type=Path,
        help="Optional completed LLM-review artifact whose audited incumbent is appended to the panel.",
    )
    parser.add_argument("--environment-version", default="kaggle-environments-1.32.7")
    args = parser.parse_args()
    if args.per_category < 1 or args.seeds < 1:
        parser.error("--per-category and --seeds must be positive")
    if "E2_transport_chain" not in args.profiles:
        parser.error("--profiles must include E2_transport_chain as the matched baseline")

    source = json.loads(args.aggregate.read_text(encoding="utf-8"))
    rows = source.get("rows", [])
    if not rows:
        raise ValueError("aggregate contains no policies")
    panel = select_panel(rows, args.per_category)
    if args.include_incumbent_review:
        review = json.loads(args.include_incumbent_review.read_text(encoding="utf-8"))
        incumbent = review.get("audit", {}).get("incumbent", {})
        genome = incumbent.get("genome")
        policy_id = incumbent.get("genome_id")
        if not isinstance(genome, dict) or policy_id is None:
            raise ValueError("incumbent review does not contain an audited incumbent genome")
        incumbent_id = f"incumbent_{policy_id}"
        if all(str(row["policy_id"]) != incumbent_id for row in panel):
            panel.append({
                "policy_id": incumbent_id,
                "genome": genome,
                "mean_score": float(incumbent.get("score", 0.0)),
                "execution_panel_category": "audited_incumbent",
                "source": "llm_review_audited_incumbent",
            })
    seeds = list(range(args.start_seed, args.start_seed + args.seeds))
    jobs = [
        {
            "episode_id": f"exec__{row['policy_id']}__{profile}__s{seed}",
            "policy_id": row["policy_id"],
            "category": row["execution_panel_category"],
            "executor_profile": profile,
            "seed": seed,
        }
        for row in panel for profile in args.profiles for seed in seeds
    ]
    domains = {
        profile: asdict(ResearchDomainKey(
            genome_schema="unified_v2",
            strategy_compiler_version=COMPILER_VERSION,
            execution_schema=("execution_v1" if profile == "E2_transport_chain" else EXECUTION_SCHEMA_VERSION),
            executor_profile=profile,
            objective_version="own_cash_v1",
            environment_version=args.environment_version,
        ))
        for profile in args.profiles
    }
    output = {
        "manifest_schema": "execution_matched_v1",
        "source_aggregate": str(args.aggregate.resolve()),
        "source_aggregate_sha256": file_sha256(args.aggregate),
        "baseline_executor": "E2_transport_chain",
        "profiles": list(args.profiles),
        "categories": list(CATEGORIES),
        "seeds": seeds,
        "policy_count": len(panel),
        "expected_episodes": len(jobs),
        "domains": domains,
        "policies": panel,
        "jobs": jobs,
        "acceptance_gates": {
            "exact_expected_episode_count": len(jobs),
            "agent_error_turns_total": 0,
            "matched_seed_coverage": True,
            "compare_delta_against": "E2_transport_chain",
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(args.output.resolve()),
        "policies": len(panel),
        "episodes": len(jobs),
    }))


if __name__ == "__main__":
    main()
