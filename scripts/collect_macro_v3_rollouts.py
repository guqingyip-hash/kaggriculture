"""Collect macro-only labels while holding one V3.1 execution genome fixed.

This is the missing causal adapter for alternating optimization: a macro
candidate cannot silently fall back to the legacy E2 profile during a macro
block.  Every row records both the variable macro genome and the fixed V3.1
execution genome used to realise it.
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
from farm_agent.execution_genome import execution_genome_v3_from_dict
from farm_agent.execution_profiles import execution_profile_from_genome_v3
from farm_agent.strategy_compiler import COMPILER_VERSION, compile_strategy
from farm_agent.unified_genome_v2 import SCHEMA_VERSION, unified_genome_v2_from_dict
from scripts.collect_unified_v2_rollouts import completed, output_lock
from scripts.evaluate import RUNS_DIR, resolve_opponents


def _load_execution(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    data = payload.get("execution_genome", payload)
    if not isinstance(data, dict):
        raise ValueError("execution artifact must contain an execution_genome object")
    execution_genome_v3_from_dict(data)
    return data


def _episode_id(macro_id: str, opponent: str, seed: int, seat: int) -> str:
    return f"macro_v3_{macro_id}__{opponent}__s{seed}__seat{seat}"


def _run(task: tuple[dict[str, Any], dict[str, Any], str, str, int, int]) -> dict[str, Any]:
    candidate, fixed_execution, opponent_name, opponent_spec, seed, seat = task
    macro_data = candidate["genome"]
    macro = unified_genome_v2_from_dict(macro_data)
    execution = execution_genome_v3_from_dict(fixed_execution)
    strategy = compile_strategy(macro, executor_id="E_v3_fixed_macro_block")
    executor = execution_profile_from_genome_v3(execution, profile_id="E_v3_fixed_macro_block")
    agent = compiled_strategy_agent(strategy, executor_override=executor)
    env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
    env.run([agent, opponent_spec] if seat == 0 else [opponent_spec, agent])
    final = env.steps[-1]
    own, rival = final[seat], final[1 - seat]
    errors = sum(bool(log[seat].get("stderr", "")) for log in env.logs if isinstance(log, list) and len(log) > seat)
    score, rival_score = float(own.reward or 0.0), float(rival.reward or 0.0)
    macro_id = str(candidate["genome_id"])
    return {
        "label_schema": "macro_v3_rollout_v1",
        "episode_id": _episode_id(macro_id, opponent_name, seed, seat),
        "policy_schema_version": SCHEMA_VERSION,
        "strategy_compiler_version": COMPILER_VERSION,
        "genome_id": macro_id,
        "genome": macro_data,
        "macro_genome": macro_data,
        "macro_genome_hash": hashlib.sha256(json.dumps(macro_data, sort_keys=True).encode()).hexdigest()[:16],
        "execution_genome": fixed_execution,
        "executor_id": executor.profile_id,
        "executor_version": executor.version,
        "source_arm": str(candidate.get("source_arm", "macro_v3_unspecified")),
        "generation": int(candidate.get("generation", 0)),
        "opponent": opponent_name, "seed": seed, "seat": seat,
        "final_score": score, "opponent_score": rival_score,
        "score_difference": score - rival_score,
        "outcome": "win" if score > rival_score else "loss" if score < rival_score else "tie",
        "agent_error_turns": errors,
        "domain_key": {
            "experiment": "macro_v3_fixed_execution",
            "macro_schema": SCHEMA_VERSION,
            "compiler": COMPILER_VERSION,
            "execution_schema": "execution_v3",
            "execution_hash": hashlib.sha256(json.dumps(fixed_execution, sort_keys=True).encode()).hexdigest()[:16],
        },
    }


def _failure(task: tuple[dict[str, Any], dict[str, Any], str, str, int, int], error: Exception) -> dict[str, Any]:
    """Turn one environment failure into a Gate-visible label, not a crash."""
    candidate, fixed_execution, opponent_name, _opponent_spec, seed, seat = task
    macro_data, macro_id = candidate["genome"], str(candidate["genome_id"])
    return {
        "label_schema": "macro_v3_rollout_v1",
        "episode_id": _episode_id(macro_id, opponent_name, seed, seat),
        "policy_schema_version": SCHEMA_VERSION, "strategy_compiler_version": COMPILER_VERSION,
        "genome_id": macro_id, "genome": macro_data, "macro_genome": macro_data,
        "macro_genome_hash": hashlib.sha256(json.dumps(macro_data, sort_keys=True).encode()).hexdigest()[:16],
        "execution_genome": fixed_execution, "executor_id": "E_v3_fixed_macro_block",
        "executor_version": "unavailable_due_to_collector_failure",
        "source_arm": str(candidate.get("source_arm", "macro_v3_unspecified")),
        "generation": int(candidate.get("generation", 0)), "opponent": opponent_name, "seed": seed, "seat": seat,
        "final_score": 0.0, "opponent_score": 0.0, "score_difference": 0.0,
        "outcome": "collector_error", "agent_error_turns": 1,
        "collector_failure": {"type": type(error).__name__, "message": str(error)[:1000]},
        "domain_key": {"experiment": "macro_v3_fixed_execution", "macro_schema": SCHEMA_VERSION,
                       "compiler": COMPILER_VERSION, "execution_schema": "execution_v3",
                       "execution_hash": hashlib.sha256(json.dumps(fixed_execution, sort_keys=True).encode()).hexdigest()[:16]},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("execution", type=Path)
    parser.add_argument("--opponents", nargs="+", default=["pass"])
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=96000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    payload = json.loads(args.population.read_text(encoding="utf-8"))
    if payload.get("policy_schema_version") != SCHEMA_VERSION:
        raise ValueError("expected a unified_v2 macro population")
    rows = list(payload.get("rows", []))
    if not rows:
        raise ValueError("macro population is empty")
    for row in rows:
        unified_genome_v2_from_dict(row["genome"])
    fixed_execution = _load_execution(args.execution)
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    args.output.parent.mkdir(parents=True, exist_ok=True)

    with output_lock(args.output):
        done = completed(args.output) if args.resume else set()
        tasks = []
        for row in rows:
            for opponent_name, opponent_spec in opponents:
                for seed in range(args.start_seed, args.start_seed + args.seeds):
                    for seat in (0, 1):
                        if _episode_id(str(row["genome_id"]), opponent_name, seed, seat) not in done:
                            tasks.append((row, fixed_execution, opponent_name, opponent_spec, seed, seat))
        with args.output.open("a" if args.resume else "w", encoding="utf-8") as stream:
            with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
                futures = {pool.submit(_run, task): task for task in tasks}
                for future in concurrent.futures.as_completed(futures):
                    try:
                        result = future.result()
                    except Exception as error:
                        result = _failure(futures[future], error)
                    stream.write(json.dumps(result, sort_keys=True) + "\n"); stream.flush(); os.fsync(stream.fileno())
                    print(json.dumps({"episode_id": result["episode_id"], "score": result["final_score"], "errors": result["agent_error_turns"]}), flush=True)
        completed(args.output)
    print(f"Labels saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
