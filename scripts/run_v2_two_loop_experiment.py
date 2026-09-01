"""Concrete resumable runner for the first real two-loop V2 cycle.

Macro rounds use UnifiedPolicyGenomeV2.  The macro loop fixes E2.  Execution
rounds use the existing matched executor profiles while fixing each selected
macro genome.  Every expensive command is resumable and every artifact is
written below the cycle output directory.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.dual_loop_orchestrator import CycleManifest, CycleState, RoundResult


def _run(*args: str) -> None:
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _summary(report_path: Path, *, candidate_count: int, episode_count: int, round_name: str, metadata: dict | None = None) -> RoundResult:
    rows = _rows(report_path)
    errors = sum(int(row.get("agent_error_turns", 0)) for row in rows)
    scores = [float(row.get("final_score", row.get("score", 0.0))) for row in rows]
    return RoundResult(
        round_name, "completed", str(report_path.resolve()), candidate_count, episode_count, errors,
        metadata={
            "max_score": max(scores, default=0.0),
            "mean_score": sum(scores) / len(scores) if scores else 0.0,
            "label_schema": report_path.suffix,
            **(metadata or {}),
        },
    )


def _opponents(manifest: CycleManifest) -> list[str]:
    return list(manifest.opponents) or ["pass"]


def _force_executor(population: Path, executor_id: str) -> None:
    """Make the fixed-E macro domain explicit in every candidate row."""
    payload = json.loads(population.read_text(encoding="utf-8"))
    changed = False
    for row in payload.get("rows", []):
        if row["genome"].get("executor_profile") != executor_id:
            row["genome"]["executor_profile"] = executor_id
            changed = True
    if payload.get("fixed_executor") != executor_id:
        payload["fixed_executor"] = executor_id
        changed = True
    if changed:
        population.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _assert_fixed_executor(population: Path, executor_id: str) -> None:
    """Fail before collection if a macro population is not causally clean."""
    payload = json.loads(population.read_text(encoding="utf-8"))
    profiles = sorted({str(row["genome"].get("executor_profile")) for row in payload.get("rows", [])})
    if profiles != [executor_id]:
        raise ValueError(
            f"macro population is not fixed to {executor_id}; found profiles={profiles}"
        )


def run_round(round_name: str, manifest: CycleManifest, state: CycleState) -> RoundResult:
    out = Path(manifest.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    parameters = dict(getattr(manifest, "parameters", {}))
    start_seed = min(manifest.seeds)
    seed_count = len(manifest.seeds)
    opponents = _opponents(manifest)
    rollout_workers = int(parameters.get("rollout_workers", 8))
    variation_policy = str(parameters.get("variation_policy", "balanced_v1"))
    if rollout_workers < 1:
        raise ValueError("parameters.rollout_workers must be positive")

    if round_name == "macro_r1":
        population = out / "macro_r1_population.json"
        labels = out / "macro_r1_labels.jsonl"
        surrogate = out / "macro_r1_surrogate.json"
        source = Path(parameters["source_v1_labels"]) if parameters.get("source_v1_labels") else None
        phase_review = parameters.get("phase_only_incumbent_review")
        macro_review = parameters.get("macro_only_incumbent_review")
        llm_patch = parameters.get("llm_genome_patch")
        if not population.exists():
            if phase_review:
                _run("scripts/build_island_population.py", "--size", str(manifest.budget.macro_r1_candidates), "--seed", str(start_seed), "--fixed-executor", manifest.fixed_executor_id, "--variation-policy", variation_policy, "--phase-only-incumbent-review", str(phase_review), "--output", str(population))
            elif macro_review:
                _run("scripts/build_island_population.py", "--size", str(manifest.budget.macro_r1_candidates), "--seed", str(start_seed), "--fixed-executor", manifest.fixed_executor_id, "--variation-policy", variation_policy, "--macro-only-incumbent-review", str(macro_review), "--output", str(population))
            elif llm_patch:
                _run("scripts/build_island_population.py", "--size", str(manifest.budget.macro_r1_candidates), "--seed", str(start_seed), "--fixed-executor", manifest.fixed_executor_id, "--variation-policy", variation_policy, "--llm-genome-patch", str(llm_patch), "--output", str(population))
            elif source and source.exists():
                _run("scripts/build_island_population.py", "--source-labels", str(source), "--size", str(manifest.budget.macro_r1_candidates), "--seed", str(start_seed), "--fixed-executor", manifest.fixed_executor_id, "--variation-policy", variation_policy, "--output", str(population))
            else:
                _run("scripts/build_island_population.py", "--size", str(manifest.budget.macro_r1_candidates), "--seed", str(start_seed), "--fixed-executor", manifest.fixed_executor_id, "--variation-policy", variation_policy, "--output", str(population))
        # Always repair and then assert.  A previous failed build may have
        # left a population file behind before the old code reached its
        # force-executor step.
        _force_executor(population, manifest.fixed_executor_id)
        _assert_fixed_executor(population, manifest.fixed_executor_id)
        collect = ["scripts/collect_unified_v2_rollouts.py", str(population), "--opponents", *opponents, "--seeds", str(seed_count), "--start-seed", str(start_seed), "--output", str(labels), "--resume", "--workers", str(rollout_workers)]
        if len(manifest.seats) == 1:
            collect.append("--single-balanced-seat")
        _run(*collect)
        _run("scripts/train_unified_v2_surrogates.py", str(labels), "--output", str(surrogate))
        return _summary(labels, candidate_count=manifest.budget.macro_r1_candidates, episode_count=len(_rows(labels)), round_name=round_name)

    if round_name == "macro_r2":
        labels = out / "macro_r1_labels.jsonl"
        surrogate = out / "macro_r1_surrogate.json"
        population = out / "macro_r2_population.json"
        labels_r2 = out / "macro_r2_labels.jsonl"
        surrogate_r2 = out / "macro_r2_surrogate.json"
        if parameters.get("phase_only_incumbent_review"):
            _run("scripts/evolve_phase_control_population.py", str(labels), str(surrogate), "--size", str(manifest.budget.macro_r2_candidates), "--seed", str(start_seed + 1), "--fixed-executor", manifest.fixed_executor_id, "--variation-policy", variation_policy, "--output", str(population))
        elif parameters.get("macro_only_incumbent_review"):
            _run("scripts/evolve_macro_control_population.py", str(labels), str(surrogate), "--size", str(manifest.budget.macro_r2_candidates), "--seed", str(start_seed + 1), "--fixed-executor", manifest.fixed_executor_id, "--variation-policy", variation_policy, "--output", str(population))
        else:
            _run("scripts/evolve_island_population.py", str(labels), str(surrogate), "--size", str(manifest.budget.macro_r2_candidates), "--seed", str(start_seed + 1), "--generation", "1", "--fixed-executor", manifest.fixed_executor_id, "--output", str(population))
        _assert_fixed_executor(population, manifest.fixed_executor_id)
        collect = ["scripts/collect_unified_v2_rollouts.py", str(population), "--opponents", *opponents, "--seeds", str(seed_count), "--start-seed", str(start_seed), "--output", str(labels_r2), "--resume", "--workers", str(rollout_workers)]
        if len(manifest.seats) == 1:
            collect.append("--single-balanced-seat")
        _run(*collect)
        _run("scripts/train_unified_v2_surrogates.py", str(labels_r2), "--output", str(surrogate_r2))
        return _summary(labels_r2, candidate_count=manifest.budget.macro_r2_candidates, episode_count=len(_rows(labels_r2)), round_name=round_name)

    if round_name == "execution_r1":
        macro_labels = out / "macro_r2_labels.jsonl"
        macro_aggregate = out / "macro_r2_aggregate.json"
        execution_manifest = out / "execution_r1_manifest.json"
        labels = out / "execution_r1_labels.jsonl"
        traces = out / "execution_r1_traces.jsonl"
        aggregate = out / "execution_r1_aggregate.json"
        surrogate = out / "execution_r1_surrogate.json"
        _run("scripts/aggregate_unified_v2_rollouts.py", str(macro_labels), "--minimum-seeds", str(seed_count), "--output", str(macro_aggregate))
        # build_execution_matched_experiment deliberately covers five macro
        # categories.  Divide by that actual panel width so a small smoke
        # still contains one policy in every category.
        per_category = max(1, manifest.budget.execution_r1_candidates // 5)
        _run("scripts/build_execution_matched_experiment.py", str(macro_aggregate), "--per-category", str(per_category), "--seeds", str(seed_count), "--start-seed", str(start_seed), "--output", str(execution_manifest))
        _run("scripts/collect_execution_matched.py", str(execution_manifest), "--output", str(labels), "--trace-output", str(traces), "--resume")
        _run("scripts/aggregate_execution_matched.py", str(labels), "--output", str(aggregate))
        _run("scripts/train_execution_surrogate.py", str(labels), "--output", str(surrogate))
        return _summary(labels, candidate_count=json.loads(execution_manifest.read_text(encoding="utf-8"))["policy_count"], episode_count=len(_rows(labels)), round_name=round_name, metadata={"aggregate_path": str(aggregate.resolve()), "surrogate_path": str(surrogate.resolve())})

    if round_name == "execution_r2":
        execution_manifest = out / "execution_r1_manifest.json"
        labels_r1 = out / "execution_r1_labels.jsonl"
        surrogate = out / "execution_r1_surrogate.json"
        manifest_r2 = out / "execution_r2_manifest.json"
        labels_r2 = out / "execution_r2_labels.jsonl"
        traces_r2 = out / "execution_r2_traces.jsonl"
        aggregate_r2 = out / "execution_r2_aggregate.json"
        _run("scripts/build_execution_round2_manifest.py", str(execution_manifest), str(labels_r1), str(surrogate), "--seeds", str(seed_count), "--start-seed", str(start_seed + 1000), "--output", str(manifest_r2))
        _run("scripts/collect_execution_matched.py", str(manifest_r2), "--output", str(labels_r2), "--trace-output", str(traces_r2), "--resume")
        _run("scripts/aggregate_execution_matched.py", str(labels_r2), "--output", str(aggregate_r2))
        return _summary(labels_r2, candidate_count=json.loads(manifest_r2.read_text(encoding="utf-8"))["policy_count"], episode_count=len(_rows(labels_r2)), round_name=round_name, metadata={"aggregate_path": str(aggregate_r2.resolve())})

    raise ValueError(f"unknown round {round_name}")


if __name__ == "__main__":
    raise SystemExit("Use scripts/run_two_loop_cycle.py with runner scripts.run_v2_two_loop_experiment:run_round")
