"""Build a clean, fixed-executor four-island V2 population."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.island_ea import ISLAND_NAMES, IslandPopulationManager, variation_policy_by_name
from farm_agent.unified_genome_v2 import SCHEMA_VERSION, unified_genome_v2_from_dict


def read_rows(path: Path | None) -> list[dict]:
    if path is None:
        return []
    if not path.exists():
        raise FileNotFoundError(path)
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=63300)
    parser.add_argument("--source-labels", type=Path)
    parser.add_argument("--llm-genome-patch", type=Path, help="validated handoff artifact containing genome_patch.candidate_genome")
    parser.add_argument(
        "--phase-only-incumbent-review",
        type=Path,
        help="Completed LLM review whose audited incumbent seeds a phase-only population.",
    )
    parser.add_argument(
        "--macro-only-incumbent-review",
        type=Path,
        help="Completed LLM review whose audited incumbent seeds a macro-only population.",
    )
    parser.add_argument("--fixed-executor", default="E2_transport_chain")
    parser.add_argument("--variation-policy", default="balanced_v1")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    variation_policy = variation_policy_by_name(args.variation_policy)
    if args.size < len(ISLAND_NAMES):
        parser.error(f"--size must be at least {len(ISLAND_NAMES)}")

    manager = IslandPopulationManager(fixed_executor=args.fixed_executor)
    proposal_genomes = []
    phase_incumbent = None
    macro_incumbent = None
    if args.llm_genome_patch:
        proposal = json.loads(args.llm_genome_patch.read_text(encoding="utf-8"))
        patch = proposal.get("genome_patch")
        if not isinstance(patch, dict) or not isinstance(patch.get("candidate_genome"), dict):
            parser.error("--llm-genome-patch has no validated candidate_genome")
        proposal_genomes.append(unified_genome_v2_from_dict(patch["candidate_genome"]))
    if args.phase_only_incumbent_review:
        if args.source_labels or args.llm_genome_patch or args.macro_only_incumbent_review:
            parser.error("--phase-only-incumbent-review cannot be combined with transfer inputs")
        review = json.loads(args.phase_only_incumbent_review.read_text(encoding="utf-8"))
        genome = review.get("audit", {}).get("incumbent", {}).get("genome")
        if not isinstance(genome, dict):
            parser.error("phase-only review has no audited incumbent genome")
        phase_incumbent = unified_genome_v2_from_dict(genome)
        rows = manager.phase_control_population(phase_incumbent, size=args.size, seed=args.seed, variation_policy=variation_policy)
    elif args.macro_only_incumbent_review:
        if args.source_labels or args.llm_genome_patch:
            parser.error("--macro-only-incumbent-review cannot be combined with transfer inputs")
        review = json.loads(args.macro_only_incumbent_review.read_text(encoding="utf-8"))
        genome = review.get("audit", {}).get("incumbent", {}).get("genome")
        if not isinstance(genome, dict):
            parser.error("macro-only review has no audited incumbent genome")
        macro_incumbent = unified_genome_v2_from_dict(genome)
        rows = manager.macro_control_population(macro_incumbent, size=args.size, seed=args.seed, variation_policy=variation_policy)
    else:
        rows = manager.initial_population(
            args.size,
            seed=args.seed,
            source_rows=read_rows(args.source_labels),
            proposal_genomes=proposal_genomes,
        )
    payload = {
        "kind": "unified_v2_island_population",
        "policy_schema_version": SCHEMA_VERSION,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "seed": args.seed,
        "size": len(rows),
        "fixed_executor": args.fixed_executor,
        "variation_policy": args.variation_policy,
        "variation_arm_counts": {
            arm: sum(arm in row["source_arm"] for row in rows)
            for arm in variation_policy.quotas(args.size)
        },
        "islands": list(ISLAND_NAMES),
        "island_counts": {
            island: sum(row["island_id"] == island for row in rows)
            for island in ISLAND_NAMES
        },
        "source_labels": str(args.source_labels.resolve()) if args.source_labels else None,
        "llm_genome_patch": str(args.llm_genome_patch.resolve()) if args.llm_genome_patch else None,
        "phase_only_incumbent_review": (
            str(args.phase_only_incumbent_review.resolve())
            if args.phase_only_incumbent_review else None
        ),
        "macro_only_incumbent_review": (
            str(args.macro_only_incumbent_review.resolve())
            if args.macro_only_incumbent_review else None
        ),
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(args.output.resolve()),
        "size": len(rows),
        "fixed_executor": args.fixed_executor,
        "island_counts": payload["island_counts"],
    }, indent=2))


if __name__ == "__main__":
    main()
