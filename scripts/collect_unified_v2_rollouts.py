"""Collect reproducible V2 labels with explicit executor-version metadata."""

import argparse
import concurrent.futures
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.compiled_agent import compiled_strategy_agent
from farm_agent.dataset import partition_axes, stable_partition
from farm_agent.execution_profiles import get_execution_profile
from farm_agent.strategy_compiler import COMPILER_VERSION, compile_strategy
from farm_agent.unified_genome_v2 import (
    SCHEMA_VERSION, unified_genome_v2_from_dict,
)
from scripts.evaluate import RUNS_DIR, resolve_opponents


def completed(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {
        str(json.loads(line)["episode_id"])
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def run_episode(task: tuple[dict[str, Any], str, str, int, int]) -> dict[str, Any]:
    """Run one independent episode in a process-safe worker."""
    row, opponent_name, opponent_spec, seed, seat = task
    genome_id = int(row["genome_id"])
    genome = unified_genome_v2_from_dict(row["genome"])
    executor = get_execution_profile(genome.executor_profile)
    strategy = compile_strategy(genome, executor_id=genome.executor_profile)
    candidate = compiled_strategy_agent(strategy, executor_override=executor)

    episode_id = f"v2_g{genome_id}__{opponent_name}__s{seed}__seat{seat}"
    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 720, "seed": seed},
        debug=False,
    )
    env.run([candidate, opponent_spec] if seat == 0 else [opponent_spec, candidate])
    final_step = env.steps[-1]
    own, rival = final_step[seat], final_step[1 - seat]
    score, other = float(own.reward or 0.0), float(rival.reward or 0.0)
    errors = sum(
        bool(log[seat].get("stderr", ""))
        for log in env.logs
        if isinstance(log, list) and len(log) > seat
    )
    return {
        "episode_id": episode_id,
        "policy_schema_version": SCHEMA_VERSION,
        "strategy_compiler_version": COMPILER_VERSION,
        "executor_id": executor.profile_id,
        "executor_version": executor.version,
        "genome_id": genome_id,
        "island_id": str(row.get("island_id", "unknown")),
        "source_arm": str(row.get("source_arm", "unspecified")),
        "generation": int(row.get("generation", 0)),
        "genome": row["genome"],
        "opponent": opponent_name,
        "seed": seed,
        "seat": seat,
        "final_score": score,
        "opponent_score": other,
        "score_difference": score - other,
        "outcome": "win" if score > other else "loss" if score < other else "tie",
        "agent_error_turns": errors,
        "genome_partition": stable_partition(f"v2-genome:{genome_id}"),
        **partition_axes(seed=seed, opponent=opponent_name, town_signature="unknown_at_opening"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("--opponents", nargs="+", required=True)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=40000)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--single-balanced-seat", action="store_true")
    parser.add_argument(
        "--workers", type=int, default=1,
        help="independent rollout processes; use 8 only after a smoke test",
    )
    args = parser.parse_args()
    if args.seeds < 1 or args.start_seed < 0 or args.workers < 1:
        parser.error("seeds must be positive, start-seed non-negative, workers positive")
    payload = json.loads(args.population.read_text(encoding="utf-8"))
    if payload.get("policy_schema_version") != SCHEMA_VERSION:
        raise ValueError("population is not a unified_v2 population")
    rows = payload["rows"][:args.limit] if args.limit is not None else payload["rows"]
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    done = completed(args.output) if args.resume else set()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tasks: list[tuple[dict[str, Any], str, str, int, int]] = []
    for row in rows:
        genome_id = int(row["genome_id"])
        for opponent_name, opponent_spec in opponents:
            for seed in range(args.start_seed, args.start_seed + args.seeds):
                seats = (
                    (int(hashlib.sha256(
                        f"{genome_id}|{opponent_name}|{seed}".encode()
                    ).hexdigest()[:8], 16) % 2,)
                    if args.single_balanced_seat else (0, 1)
                )
                for seat in seats:
                    episode_id = f"v2_g{genome_id}__{opponent_name}__s{seed}__seat{seat}"
                    if episode_id not in done:
                        tasks.append((row, opponent_name, opponent_spec, seed, seat))

    def write_record(stream, record: dict[str, Any]) -> None:
        stream.write(json.dumps(record, sort_keys=True) + "\n")
        stream.flush()
        print(json.dumps({
            "episode_id": record["episode_id"],
            "score_difference": record["score_difference"],
            "errors": record["agent_error_turns"],
        }), flush=True)

    with args.output.open("a" if args.resume else "w", encoding="utf-8") as stream:
        if args.workers == 1:
            for task in tasks:
                write_record(stream, run_episode(task))
        else:
            try:
                with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
                    futures = [pool.submit(run_episode, task) for task in tasks]
                    for future in concurrent.futures.as_completed(futures):
                        write_record(stream, future.result())
            except PermissionError:
                print("parallel workers unavailable; falling back to sequential collection", flush=True)
                for task in tasks:
                    write_record(stream, run_episode(task))
    print(f"Labels saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
