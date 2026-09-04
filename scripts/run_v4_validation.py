"""Run structural, runtime, 20-game smoke and 100-game V4 validation Gates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def call(*args: str) -> None:
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def validate_labels(path: Path, expected: int) -> list[dict]:
    result = rows(path)
    if len(result) != expected:
        raise RuntimeError(f"expected {expected} labels, found {len(result)}")
    if any(int(row.get("agent_error_turns", 0)) for row in result):
        raise RuntimeError("V4 validation contains Agent errors")
    if any(len(row.get("trajectory", [])) != 30 for row in result):
        raise RuntimeError("V4 validation contains incomplete trajectories")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("runs/optimization_agent_v4"))
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--v3-pass-baseline", type=float, default=0.25)
    args = parser.parse_args()
    root = args.root
    probes = root / "representability" / "population.json"
    probe_labels = root / "representability" / "labels.jsonl"
    call("scripts/generate_v4_mechanism_probes.py", "--output", str(probes))
    call("scripts/collect_v4_rollouts.py", str(probes), "--opponents", "pass", "--seeds", "1", "--seats", "0",
         "--workers", str(args.workers), "--output", str(probe_labels), "--resume")
    validate_labels(probe_labels, 7)
    representation_report = ROOT / "reports" / "v4_representability.json"
    call("scripts/audit_v4_representability.py", "--runtime-labels", str(probe_labels),
         "--v3-pass-baseline", str(args.v3_pass_baseline), "--output", str(representation_report))
    representation = json.loads(representation_report.read_text(encoding="utf-8"))
    if not representation["structural_gate_passed"] or not representation["runtime_gate_passed"]:
        raise RuntimeError("V4 representability Gate failed; do not start search")

    smoke_population = root / "smoke" / "population.json"
    smoke_labels = root / "smoke" / "labels.jsonl"
    call("scripts/generate_v4_population.py", "--size", "20",
         "--v3-macro-panels", str(ROOT / "runs/optimization_agent_v3_1/outer_030/macro/cycle_004/macro_panels.json"),
         "--v3-execution", str(ROOT / "runs/optimization_agent_v3_1/outer_030/execution/execution_incumbent.json"),
         "--output", str(smoke_population))
    call("scripts/collect_v4_rollouts.py", str(smoke_population), "--opponents", "pass", "--seeds", "1", "--seats", "0",
         "--workers", str(args.workers), "--output", str(smoke_labels), "--resume")
    smoke = validate_labels(smoke_labels, 20)
    population = json.loads(smoke_population.read_text(encoding="utf-8"))
    score_by_id = {str(row["candidate_id"]): float(row["final_score"]) for row in smoke}
    selected = sorted(population["rows"], key=lambda row: score_by_id[str(row["candidate_id"])], reverse=True)[:10]
    stability_population = root / "stability_100" / "population.json"
    stability_labels = root / "stability_100" / "labels.jsonl"
    write(stability_population, {"population_schema": "v4_joint_population_v1", "rows": selected})
    call("scripts/collect_v4_rollouts.py", str(stability_population), "--opponents", "pass", "--seeds", "10",
         "--start-seed", "402000", "--seats", "0", "--workers", str(args.workers),
         "--output", str(stability_labels), "--resume")
    stability = validate_labels(stability_labels, 100)
    scores = [float(row["final_score"]) for row in stability]
    report = {
        "schema": "v4_presearch_validation_v1", "status": "passed", "agent_error_turns": 0,
        "representability_report": str(representation_report.resolve()),
        "smoke_labels": 20, "stability_labels": 100,
        "stability_mean": statistics.mean(scores), "stability_p10": sorted(scores)[9],
        "stability_max": max(scores),
    }
    write(root / "validation_report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
