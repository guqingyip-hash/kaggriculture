"""Resume-safe real rollouts for joint MacroV4 + ExecutionV4 candidates."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_agent_v4 import compiled_strategy_agent_v4
from farm_agent.execution_genome_v4 import EXECUTION_V4_SCHEMA_VERSION, execution_genome_v4_from_dict
from farm_agent.macro_genome_v4 import MACRO_V4_SCHEMA_VERSION, macro_genome_v4_from_dict
from farm_agent.strategy_compiler_v4 import COMPILER_V4_VERSION, compile_strategy_v4
from farm_agent.telemetry import observation_features
from farm_agent.trajectory_labels import attach_horizon_labels
from scripts.collect_unified_v2_rollouts import completed, output_lock
from scripts.evaluate import RUNS_DIR, resolve_opponents
from scripts.trace_action_value import trace_episode


LABEL_SCHEMA = "joint_v4_rollout_v1"


def stable_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def episode_id(candidate_id: str, opponent: str, seed: int, seat: int) -> str:
    return f"joint_v4_{candidate_id}__{opponent}__s{seed}__seat{seat}"


def load_population(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("population_schema") != "v4_joint_population_v1":
        raise ValueError("expected v4_joint_population_v1")
    rows = list(payload.get("rows", []))
    if not rows:
        raise ValueError("V4 population is empty")
    ids = [str(row["candidate_id"]) for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("V4 population contains duplicate candidate IDs")
    for row in rows:
        macro_genome_v4_from_dict(row["macro_genome"])
        execution_genome_v4_from_dict(row["execution_genome"])
    return rows


def run_one(task: tuple[dict[str, Any], str, str, int, int]) -> dict[str, Any]:
    candidate, opponent_name, opponent_spec, seed, seat = task
    macro = macro_genome_v4_from_dict(candidate["macro_genome"])
    execution = execution_genome_v4_from_dict(candidate["execution_genome"])
    base_agent = compiled_strategy_agent_v4(compile_strategy_v4(macro), execution)
    daily: dict[int, dict[str, Any]] = {}

    def traced_agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        day = int(obs.get("day", 0))
        if day not in daily:
            features = observation_features(obs)
            daily[day] = {
                "day": day, "money": float(features["own"]["money"]),
                "features": features,
            }
        return base_agent(obs)

    env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
    env.run([traced_agent, opponent_spec] if seat == 0 else [opponent_spec, traced_agent])
    final = env.steps[-1]
    own, rival = final[seat], final[1 - seat]
    own_score, rival_score = float(own.reward or 0), float(rival.reward or 0)
    errors = sum(
        bool(log[seat].get("stderr", ""))
        for log in env.logs if isinstance(log, list) and len(log) > seat
    )
    candidate_id = str(candidate["candidate_id"])
    execution_audit = trace_episode(env, seat, keep_trace=False)
    return {
        "label_schema": LABEL_SCHEMA,
        "episode_id": episode_id(candidate_id, opponent_name, seed, seat),
        "candidate_id": candidate_id,
        "macro_schema_version": MACRO_V4_SCHEMA_VERSION,
        "execution_schema_version": EXECUTION_V4_SCHEMA_VERSION,
        "strategy_compiler_version": COMPILER_V4_VERSION,
        "environment_version": "1.32.7",
        "macro_genome": candidate["macro_genome"],
        "execution_genome": candidate["execution_genome"],
        "macro_hash": stable_hash(candidate["macro_genome"]),
        "execution_hash": stable_hash(candidate["execution_genome"]),
        "mechanism_source": str(candidate.get("mechanism_source", "unspecified")),
        "source_island": str(candidate.get("source_island", "unspecified")),
        "generation": int(candidate.get("generation", 0)),
        "opponent": opponent_name, "seed": seed, "seat": seat,
        "final_score": own_score, "opponent_score": rival_score,
        "score_difference": own_score - rival_score,
        "outcome": "win" if own_score > rival_score else "loss" if own_score < rival_score else "tie",
        "agent_error_turns": errors,
        "execution_audit": execution_audit,
        "trajectory": attach_horizon_labels(daily.values(), terminal_score=own_score),
        "domain_key": {
            "experiment": "joint_v4", "macro_schema": MACRO_V4_SCHEMA_VERSION,
            "execution_schema": EXECUTION_V4_SCHEMA_VERSION, "compiler": COMPILER_V4_VERSION,
        },
    }


def failure(task: tuple[dict[str, Any], str, str, int, int], error: Exception) -> dict[str, Any]:
    candidate, opponent_name, _spec, seed, seat = task
    return {
        "label_schema": LABEL_SCHEMA,
        "episode_id": episode_id(str(candidate["candidate_id"]), opponent_name, seed, seat),
        "candidate_id": str(candidate["candidate_id"]), "macro_schema_version": MACRO_V4_SCHEMA_VERSION,
        "execution_schema_version": EXECUTION_V4_SCHEMA_VERSION,
        "strategy_compiler_version": COMPILER_V4_VERSION, "macro_genome": candidate["macro_genome"],
        "execution_genome": candidate["execution_genome"], "mechanism_source": candidate.get("mechanism_source", "unspecified"),
        "source_island": candidate.get("source_island", "unspecified"), "generation": candidate.get("generation", 0),
        "opponent": opponent_name, "seed": seed, "seat": seat, "final_score": 0.0,
        "opponent_score": 0.0, "score_difference": 0.0, "outcome": "collector_error",
        "agent_error_turns": 1, "trajectory": [],
        "collector_failure": {"type": type(error).__name__, "message": str(error)[:1000]},
        "domain_key": {"experiment": "joint_v4", "macro_schema": MACRO_V4_SCHEMA_VERSION,
                       "execution_schema": EXECUTION_V4_SCHEMA_VERSION, "compiler": COMPILER_V4_VERSION},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("--opponents", nargs="+", default=["pass"])
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=400000)
    parser.add_argument("--seats", nargs="+", type=int, choices=(0, 1), default=[0])
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    population = load_population(args.population)
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with output_lock(args.output):
        done = completed(args.output) if args.resume else set()
        tasks = [
            (candidate, opponent_name, opponent_spec, seed, seat)
            for candidate in population
            for opponent_name, opponent_spec in opponents
            for seed in range(args.start_seed, args.start_seed + args.seeds)
            for seat in args.seats
            if episode_id(str(candidate["candidate_id"]), opponent_name, seed, seat) not in done
        ]
        with args.output.open("a" if args.resume else "w", encoding="utf-8") as stream:
            with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
                future_tasks = {pool.submit(run_one, task): task for task in tasks}
                for future in concurrent.futures.as_completed(future_tasks):
                    try:
                        row = future.result()
                    except Exception as error:
                        row = failure(future_tasks[future], error)
                    stream.write(json.dumps(row, sort_keys=True) + "\n")
                    stream.flush(); os.fsync(stream.fileno())
                    print(json.dumps({"episode_id": row["episode_id"], "score": row["final_score"], "errors": row["agent_error_turns"]}), flush=True)
        completed(args.output)


if __name__ == "__main__":
    main()
