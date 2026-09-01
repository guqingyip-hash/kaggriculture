"""Surrogate-prefiltered R2 evolution that changes phase genes only.

This script is deliberately not a wrapper around the general island mutation:
for a phase experiment every crop, livestock, market, land and execution
field is held fixed.  It makes a larger candidate pool by recombining phase
settings from real R1 parents, ranks the pool using the R1 regression
surrogate, and preserves one quota per island.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.island_ea import ISLAND_NAMES, PHASE_CONTROL_FIELDS, IslandPopulationManager, variation_policy_by_name
from farm_agent.unified_genome_v2 import SCHEMA_VERSION, unified_genome_v2_from_dict
from farm_agent.unified_surrogate_v2 import predict


def _rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _parents(labels: list[dict[str, Any]], limit: int) -> list:
    grouped: dict[int, list[dict[str, Any]]] = {}
    for row in labels:
        grouped.setdefault(int(row["genome_id"]), []).append(row)
    ranked = sorted(
        grouped.values(),
        key=lambda group: sum(float(row["score_difference"]) for row in group) / len(group),
        reverse=True,
    )[:limit]
    return [unified_genome_v2_from_dict(group[0]["genome"]) for group in ranked]


def _assert_phase_only(parents: list) -> None:
    baseline = asdict(parents[0])
    for parent in parents[1:]:
        values = asdict(parent)
        changed = [key for key in baseline if key not in PHASE_CONTROL_FIELDS and baseline[key] != values[key]]
        if changed:
            raise ValueError("R1 parents are not phase-only comparable: " + ", ".join(changed))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("surrogate", type=Path)
    parser.add_argument("--size", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--parent-count", type=int, default=16)
    parser.add_argument("--pool-multiplier", type=int, default=4)
    parser.add_argument("--fixed-executor", default="E2_transport_chain")
    parser.add_argument("--variation-policy", default="balanced_v1")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.size < len(ISLAND_NAMES) or args.parent_count < 1 or args.pool_multiplier < 1:
        parser.error("size, parent-count and pool-multiplier are too small")

    labels = _rows(args.labels)
    parents = _parents(labels, args.parent_count)
    if not parents:
        raise ValueError("no R1 parents available")
    _assert_phase_only(parents)
    artifact = json.loads(args.surrogate.read_text(encoding="utf-8"))
    manager = IslandPopulationManager(fixed_executor=args.fixed_executor)
    pool = manager.phase_control_population(
        parents[0], parent_genomes=parents[1:], size=args.size * args.pool_multiplier, seed=args.seed,
        variation_policy=variation_policy_by_name(args.variation_policy),
    )
    quotas = {name: args.size // len(ISLAND_NAMES) for name in ISLAND_NAMES}
    for name in ISLAND_NAMES[:args.size % len(ISLAND_NAMES)]:
        quotas[name] += 1
    chosen: list[dict[str, Any]] = []
    for island in ISLAND_NAMES:
        candidates = [row for row in pool if row["island_id"] == island]
        candidates.sort(key=lambda row: predict(artifact["regression"], row["genome"]), reverse=True)
        chosen.extend(candidates[:quotas[island]])
    for genome_id, row in enumerate(chosen):
        row["genome_id"] = genome_id
        row["generation"] = 1
        row["selection_stage"] = "phase_control_surrogate_prefilter"
    payload = {
        "kind": "unified_v2_phase_control_evolved_population",
        "policy_schema_version": SCHEMA_VERSION,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "seed": args.seed, "generation": 1, "size": len(chosen),
        "fixed_executor": args.fixed_executor, "islands": list(ISLAND_NAMES),
        "variation_policy": args.variation_policy,
        "phase_only": True, "phase_fields": list(PHASE_CONTROL_FIELDS),
        "labels": str(args.labels.resolve()), "surrogate": str(args.surrogate.resolve()),
        "parent_count": len(parents), "pool_size": len(pool), "rows": chosen,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "size": len(chosen), "pool_size": len(pool)}))


if __name__ == "__main__":
    main()
