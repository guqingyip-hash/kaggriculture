"""Gate whether V4 structurally represents the seven transferred mechanisms."""

from __future__ import annotations

from dataclasses import asdict
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.execution_genome_v4 import BASELINE_EXECUTION_GENOME_V4, CHAIN_NAMES, TASK_KINDS
from farm_agent.mechanism_seeds_v4 import MECHANISM_SEEDS_V4
from farm_agent.strategy_compiler_v4 import compile_strategy_v4


def static_checks(name, genome):
    strategy = compile_strategy_v4(genome)
    compound = genome.routes[0].stages[3]
    checks = {
        "five_stage_program": len(genome.routes[0].stages) == 5,
        "four_route_capacity": len(genome.routes) == 4,
        "bounded_public_gate": hasattr(genome, "route_gate"),
        "crop_portfolio": len(compound.crop_targets) == 5,
        "animal_portfolio": len(compound.animal_targets) == 3,
        "land_expansion": compound.land_target >= 1,
        "storage_control": len(compound.minimum_price_ratios) == 8,
        "liquidation_contract": strategy.routes[0][-1].name == "liquidation",
        "all_semantic_chains": len(CHAIN_NAMES) == 7,
        "all_atomic_task_classes": len(TASK_KINDS) >= 15,
        "no_coordinate_tape": "position" not in json.dumps(asdict(genome)).lower(),
    }
    return {"mechanism": name, "checks": checks, "coverage": sum(checks.values()) / len(checks)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime-labels", type=Path)
    parser.add_argument("--v3-pass-baseline", type=float, default=0.25)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [static_checks(name, genome) for name, genome in MECHANISM_SEEDS_V4.items()]
    runtime = None
    if args.runtime_labels and args.runtime_labels.exists():
        labels = [json.loads(line) for line in args.runtime_labels.read_text(encoding="utf-8").splitlines() if line.strip()]
        runtime = {
            "labels": len(labels), "agent_error_turns": sum(int(row.get("agent_error_turns", 0)) for row in labels),
            "complete_30_day_trajectories": sum(len(row.get("trajectory", [])) == 30 for row in labels),
            "minimum_score": min((float(row.get("final_score", 0)) for row in labels), default=0),
            "mean_pass_avoidable_share": (
                sum(float(row.get("execution_audit", {}).get("pass_avoidable_share", 1.0)) for row in labels) / len(labels)
                if labels else 1.0
            ),
        }
    report = {
        "schema": "v4_representability_gate_v1", "mechanisms": rows, "runtime": runtime,
        "structural_gate_passed": all(row["coverage"] >= 0.90 for row in rows),
        "runtime_gate_passed": bool(runtime and runtime["labels"] >= 7 and runtime["agent_error_turns"] == 0
                                    and runtime["complete_30_day_trajectories"] == runtime["labels"]
                                    and runtime["mean_pass_avoidable_share"] <= args.v3_pass_baseline),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
