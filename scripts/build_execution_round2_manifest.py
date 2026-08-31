"""Select executor profiles with the R1 execution surrogate on held-out seeds."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.unified_surrogate_v2 import predict


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("r1_manifest", type=Path)
    parser.add_argument("r1_labels", type=Path)
    parser.add_argument("surrogate", type=Path)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=62000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.r1_manifest.read_text(encoding="utf-8"))
    labels = [json.loads(line) for line in args.r1_labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    surrogate = json.loads(args.surrogate.read_text(encoding="utf-8"))
    policies = {str(row["policy_id"]): row for row in source["policies"]}
    # Keep one representative policy per category, then let the surrogate
    # choose the best executor profile for each fixed macro genome.
    selected = []
    seen_categories = set()
    for policy in source["policies"]:
        category = str(policy.get("category", policy.get("execution_panel_category", "unspecified")))
        if category in seen_categories:
            continue
        seen_categories.add(category)
        candidates = []
        for profile in source["profiles"]:
            genome = {**policy["genome"], "executor_profile": profile}
            candidates.append((predict(surrogate["regression"], genome), profile))
        _, best_profile = max(candidates)
        selected.append({**policy, "selected_executor_profile": best_profile})
    seeds = list(range(args.start_seed, args.start_seed + args.seeds))
    jobs = [
        {
            "episode_id": f"exec_r2__{row['policy_id']}__{profile}__s{seed}",
            "policy_id": row["policy_id"],
            "category": row.get("category", row.get("execution_panel_category", "unspecified")),
            "executor_profile": profile, "seed": seed,
        }
        for row in selected
        for profile in {"E2_transport_chain", row["selected_executor_profile"]}
        for seed in seeds
    ]
    output = {
        "manifest_schema": "execution_matched_v1",
        "round": "execution_r2",
        "source_r1_manifest": str(args.r1_manifest.resolve()),
        "source_r1_labels": str(args.r1_labels.resolve()),
        "surrogate": str(args.surrogate.resolve()),
        "baseline_executor": source["baseline_executor"],
        "profiles": sorted({"E2_transport_chain", *(row["selected_executor_profile"] for row in selected)}),
        "seeds": seeds, "categories": source.get("categories", []),
        "policy_count": len(selected), "expected_episodes": len(jobs),
        "domains": source["domains"],
        "policies": [
            {key: value for key, value in row.items() if key != "selected_executor_profile"}
            for row in selected
        ],
        "jobs": jobs,
        "acceptance_gates": {
            "exact_expected_episode_count": len(jobs),
            "agent_error_turns_total": 0,
            "held_out_seed_panel": True,
            "surrogate_only_selection": True,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "policies": len(selected), "episodes": len(jobs)}))


if __name__ == "__main__":
    main()
