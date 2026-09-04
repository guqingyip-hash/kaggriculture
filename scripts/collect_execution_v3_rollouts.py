"""Evaluate mixed V3 execution genomes against one fixed macro policy.

This is intentionally an execution-only experiment: the macro genome is read
once and reused for every candidate.  The collector always includes an E2-like
control unless ``--no-e2-control`` is explicitly requested.
"""

from __future__ import annotations

import argparse
import concurrent.futures
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_agent import compiled_strategy_agent
from farm_agent.execution_genome import (
    E2_EXECUTION_GENOME,
    ExecutionGenomeV3,
    execution_genome_v3_from_dict,
)
from farm_agent.execution_profiles import execution_profile_from_genome_v3
from farm_agent.strategy_compiler import COMPILER_VERSION, compile_strategy
from farm_agent.unified_genome_v2 import SCHEMA_VERSION, unified_genome_v2_from_dict
from scripts.evaluate import RUNS_DIR, resolve_opponents
from scripts.collect_unified_v2_rollouts import completed, output_lock


def _load_macro(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    # A normal policy artifact contains ``genome``.  EA populations contain
    # rows; accepting the first row makes a selected historical candidate
    # directly usable for a smoke experiment without copying it by hand.
    genome = payload.get("genome")
    if genome is None and isinstance(payload.get("rows"), list) and payload["rows"]:
        genome = payload["rows"][0].get("genome")
    if genome is None:
        genome = payload
    if not isinstance(genome, dict):
        raise ValueError("macro policy must be a unified genome object or contain a genome object")
    unified_genome_v2_from_dict(genome)
    return genome


def _load_population(path: Path, *, include_e2: bool) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("population_schema") != "execution_genome_v3_population_v1":
        raise ValueError("expected execution_genome_v3_population_v1")
    rows = list(payload["rows"])
    if include_e2:
        rows.insert(0, {
            "execution_genome_id": "E2_control",
            "source_arm": "execution_v3_e2_control",
            "generation": 0,
            "execution_genome": asdict(ExecutionGenomeV3(scheduler=E2_EXECUTION_GENOME)),
        })
    ids = [str(row["execution_genome_id"]) for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("execution population has duplicate ids")
    for row in rows:
        execution_genome_v3_from_dict(row["execution_genome"])
    return rows


def _episode_id(execution_id: str, opponent: str, seed: int, seat: int) -> str:
    return f"execution_v3_{execution_id}__{opponent}__s{seed}__seat{seat}"


def _run(task: tuple[dict[str, Any], dict[str, Any], str, str, int, int]) -> dict[str, Any]:
    macro_data, candidate, opponent_name, opponent_spec, seed, seat = task
    macro = unified_genome_v2_from_dict(macro_data)
    execution = execution_genome_v3_from_dict(candidate["execution_genome"])
    strategy = compile_strategy(macro, executor_id=macro.executor_profile)
    executor = execution_profile_from_genome_v3(
        execution, profile_id=f"E_v3_{candidate['execution_genome_id']}",
    )
    agent = compiled_strategy_agent(strategy, executor_override=executor)
    env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
    env.run([agent, opponent_spec] if seat == 0 else [opponent_spec, agent])
    final = env.steps[-1]
    own, rival = final[seat], final[1 - seat]
    errors = sum(
        bool(log[seat].get("stderr", ""))
        for log in env.logs if isinstance(log, list) and len(log) > seat
    )
    execution_id = str(candidate["execution_genome_id"])
    own_score, rival_score = float(own.reward or 0.0), float(rival.reward or 0.0)
    return {
        "label_schema": "execution_v3_rollout_v1",
        "episode_id": _episode_id(execution_id, opponent_name, seed, seat),
        "policy_schema_version": SCHEMA_VERSION,
        "strategy_compiler_version": COMPILER_VERSION,
        "macro_genome": macro_data,
        # Canonical data tooling uses ``genome`` for the fixed macro policy;
        # execution is stored separately and never mixed into macro features.
        "genome": macro_data,
        "macro_genome_hash": hashlib.sha256(json.dumps(macro_data, sort_keys=True).encode()).hexdigest()[:16],
        "execution_genome": candidate["execution_genome"],
        "execution_genome_id": execution_id,
        "executor_id": executor.profile_id,
        "executor_version": executor.version,
        "source_arm": str(candidate.get("source_arm", "unspecified")),
        "generation": int(candidate.get("generation", 0)),
        "opponent": opponent_name,
        "seed": seed,
        "seat": seat,
        "final_score": own_score,
        "opponent_score": rival_score,
        "score_difference": own_score - rival_score,
        "outcome": "win" if own_score > rival_score else "loss" if own_score < rival_score else "tie",
        "agent_error_turns": errors,
        "domain_key": {
            "experiment": "execution_v3_fixed_macro",
            "macro_schema": SCHEMA_VERSION,
            "compiler": COMPILER_VERSION,
            "execution_schema": "execution_v3",
        },
    }


def _failure(task: tuple[dict[str, Any], dict[str, Any], str, str, int, int], error: Exception) -> dict[str, Any]:
    """Preserve one failed environment call as auditable, resumable evidence.

    A collector failure must not discard sibling rollouts.  The normal cycle
    Gate will reject this label because ``agent_error_turns`` is non-zero;
    recording it first makes a restart deterministic and prevents an endless
    retry loop against a pathological environment episode.
    """
    macro_data, candidate, opponent_name, _opponent_spec, seed, seat = task
    execution_id = str(candidate["execution_genome_id"])
    return {
        "label_schema": "execution_v3_rollout_v1",
        "episode_id": _episode_id(execution_id, opponent_name, seed, seat),
        "policy_schema_version": SCHEMA_VERSION,
        "strategy_compiler_version": COMPILER_VERSION,
        "macro_genome": macro_data, "genome": macro_data,
        "macro_genome_hash": hashlib.sha256(json.dumps(macro_data, sort_keys=True).encode()).hexdigest()[:16],
        "execution_genome": candidate["execution_genome"],
        "execution_genome_id": execution_id,
        "executor_id": f"E_v3_{execution_id}", "executor_version": "unavailable_due_to_collector_failure",
        "source_arm": str(candidate.get("source_arm", "unspecified")),
        "generation": int(candidate.get("generation", 0)),
        "opponent": opponent_name, "seed": seed, "seat": seat,
        "final_score": 0.0, "opponent_score": 0.0, "score_difference": 0.0,
        "outcome": "collector_error", "agent_error_turns": 1,
        "collector_failure": {"type": type(error).__name__, "message": str(error)[:1000]},
        "domain_key": {"experiment": "execution_v3_fixed_macro", "macro_schema": SCHEMA_VERSION,
                       "compiler": COMPILER_VERSION, "execution_schema": "execution_v3"},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("macro_policy", type=Path)
    parser.add_argument("population", type=Path)
    parser.add_argument("--opponents", nargs="+", default=["pass"])
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=88000)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--no-e2-control", action="store_true")
    args = parser.parse_args()
    if args.seeds < 1 or args.workers < 1:
        raise ValueError("seeds and workers must be positive")
    macro = _load_macro(args.macro_policy)
    population = _load_population(args.population, include_e2=not args.no_e2_control)
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    args.output.parent.mkdir(parents=True, exist_ok=True)

    def pending_tasks(existing: set[str]) -> list[tuple[dict[str, Any], dict[str, Any], str, str, int, int]]:
        tasks = []
        for candidate in population:
            for opponent_name, opponent_spec in opponents:
                for seed in range(args.start_seed, args.start_seed + args.seeds):
                    for seat in (0, 1):
                        episode_id = _episode_id(str(candidate["execution_genome_id"]), opponent_name, seed, seat)
                        if episode_id not in existing:
                            tasks.append((macro, candidate, opponent_name, opponent_spec, seed, seat))
        return tasks

    def write_record(stream: Any, row: dict[str, Any]) -> None:
        stream.write(json.dumps(row, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
        print(json.dumps({"episode_id": row["episode_id"], "score": row["final_score"], "errors": row["agent_error_turns"]}), flush=True)

    # The lock plus strict re-read makes a power-loss restart append only the
    # missing episode IDs.  It also refuses a second live collector rather
    # than silently duplicating labels.
    with output_lock(args.output):
        existing = completed(args.output) if args.resume else set()
        tasks = pending_tasks(existing)
        with args.output.open("a" if args.resume else "w", encoding="utf-8") as stream:
            if args.workers == 1:
                for task in tasks:
                    try:
                        write_record(stream, _run(task))
                    except Exception as error:
                        write_record(stream, _failure(task, error))
            else:
                try:
                    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
                        futures = {pool.submit(_run, task): task for task in tasks}
                        for future in concurrent.futures.as_completed(futures):
                            task = futures[future]
                            try:
                                write_record(stream, future.result())
                            except Exception as error:
                                write_record(stream, _failure(task, error))
                except PermissionError:
                    print("parallel workers unavailable; falling back to sequential collection", flush=True)
                    for task in tasks:
                        try:
                            write_record(stream, _run(task))
                        except Exception as error:
                            write_record(stream, _failure(task, error))
        completed(args.output)
    print(f"Labels saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
