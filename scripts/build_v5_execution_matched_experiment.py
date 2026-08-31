"""Build a small, matched V5-policy x executor experiment after macro gating.

The manifest is intentionally a diagnostic panel, not an executor EA run.  It
keeps the high-level V5 route fixed and changes only the pluggable scheduler.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


PROFILES = ("E2_transport_chain", "E4_deadline_first", "E5_value_gated_chain", "E6_reservation_workload")


def _identity(row: dict) -> str:
    return str(row["policy_id"])


def _rank(rows: list[dict], key, used: set[str]) -> dict:
    for row in sorted(rows, key=key, reverse=True):
        if _identity(row) not in used:
            used.add(_identity(row))
            return row
    raise ValueError("unable to select distinct V5 panel policies")


def select_panel(rows: list[dict]) -> list[dict]:
    """Pick four non-duplicated routes with deliberately different evidence roles."""
    if len(rows) < 4:
        raise ValueError("need at least four aggregated V5 policies")
    used: set[str] = set()
    chosen = [
        ("robust_leader", _rank(rows, lambda row: (float(row["risk_adjusted_score"]), float(row["mean_score"])), used)),
        ("ceiling_leader", _rank(rows, lambda row: (float(row["best_seed_score"]), float(row["mean_score"])), used)),
    ]
    conservative = [row for row in rows if row.get("capacity_band") == "conservative"]
    chosen.append(("conservative_reference", _rank(conservative or rows, lambda row: (float(row["mean_score"]), -float(row["score_stddev"])), used)))
    chosen.append(("failure_control", _rank(rows, lambda row: (-float(row["risk_adjusted_score"]), -float(row["mean_score"])), used)))
    return [{**row, "execution_panel_role": role} for role, row in chosen]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("aggregate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=4)
    parser.add_argument("--start-seed", type=int, default=56000)
    args = parser.parse_args()
    if args.seeds < 2:
        parser.error("--seeds must be at least 2 for a matched execution panel")
    source = json.loads(args.aggregate.read_text(encoding="utf-8"))
    if source.get("dataset_schema_version") != "staged_capacity_v5_aggregate_v1":
        raise ValueError("expected a strict V5 staged-capacity aggregate")
    policies = select_panel(source["rows"])
    seeds = list(range(args.start_seed, args.start_seed + args.seeds))
    jobs = [
        {
            "episode_id": f"v5_exec__{row['policy_id']}__{profile}__s{seed}",
            "policy_id": row["policy_id"],
            "role": row["execution_panel_role"],
            "executor_profile": profile,
            "seed": seed,
        }
        for row in policies for profile in PROFILES for seed in seeds
    ]
    output = {
        "manifest_schema": "v5_execution_matched_v1",
        "source_aggregate": str(args.aggregate.resolve()),
        "source_aggregate_sha256": hashlib.sha256(args.aggregate.read_bytes()).hexdigest(),
        "baseline_executor": "E2_transport_chain",
        "profiles": list(PROFILES),
        "seeds": seeds,
        "policies": policies,
        "jobs": jobs,
        "expected_episodes": len(jobs),
        "acceptance_gates": {
            "agent_error_turns_total": 0,
            "matched_seed_coverage": True,
            "automatic_promotion": False,
            "required_report": "v5_execution_handoff_report_v1",
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "policies": len(policies), "episodes": len(jobs)}))


if __name__ == "__main__":
    main()
