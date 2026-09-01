"""Build an immutable paired experiment for one execution-layer patch.

Both variants share exactly the same macro and phase genes.  Unlike the older
profile-panel experiment, this manifest can test E2 parameter changes such as
transport priority without confounding them with a different high-level plan.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.island_ea import EXECUTION_CONTROL_FIELDS
from farm_agent.research_domain import ResearchDomainKey
from farm_agent.strategy_compiler import COMPILER_VERSION
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("review", type=Path, help="validated LLM review artifact")
    parser.add_argument("--seeds", type=int, required=True)
    parser.add_argument("--start-seed", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    review = json.loads(args.review.read_text(encoding="utf-8"))
    base_values = review.get("audit", {}).get("incumbent", {}).get("genome")
    candidate_values = review.get("genome_patch", {}).get("candidate_genome")
    if not isinstance(base_values, dict) or not isinstance(candidate_values, dict):
        raise ValueError("review must contain audited incumbent and validated candidate_genome")
    base, candidate = unified_genome_v2_from_dict(base_values), unified_genome_v2_from_dict(candidate_values)
    base_dict, candidate_dict = asdict(base), asdict(candidate)
    changed = [name for name in base_dict if base_dict[name] != candidate_dict[name]]
    illegal = [name for name in changed if name not in EXECUTION_CONTROL_FIELDS]
    if illegal:
        raise ValueError("execution patch changed non-execution fields: " + ", ".join(illegal))
    if not changed:
        raise ValueError("execution patch changes no effective field")
    executor = candidate.executor_profile
    seeds = list(range(args.start_seed, args.start_seed + args.seeds))
    domain = asdict(ResearchDomainKey(
        genome_schema="unified_v2", strategy_compiler_version=COMPILER_VERSION,
        execution_schema="execution_patch_matched_v1", executor_profile=executor,
        objective_version="own_cash_v1", environment_version="kaggriculture-local",
    ))
    jobs = [
        {"episode_id": f"execution_patch__{variant}__s{seed}", "policy_id": variant,
         "category": "execution_patch", "executor_profile": executor, "seed": seed}
        for variant in ("baseline", "candidate") for seed in seeds
    ]
    payload = {
        "manifest_schema": "execution_matched_v1", "experiment_kind": "execution_patch_matched_v1",
        "source_review": str(args.review.resolve()), "baseline_executor": executor,
        "profiles": [executor], "categories": ["execution_patch"], "seeds": seeds,
        "policy_count": 2, "expected_episodes": len(jobs), "domains": {executor: domain},
        "policies": [
            {"policy_id": "baseline", "genome": base_dict, "execution_panel_category": "execution_patch"},
            {"policy_id": "candidate", "genome": candidate_dict, "execution_panel_category": "execution_patch"},
        ],
        "jobs": jobs,
        "fixed_layers": ["macro", "phase"], "changed_execution_fields": changed,
        "acceptance_gates": {"exact_expected_episode_count": len(jobs), "agent_error_turns_total": 0, "paired_seed_coverage": True},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "episodes": len(jobs), "changed_execution_fields": changed}))


if __name__ == "__main__":
    main()
