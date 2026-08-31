"""Collect reproducible V2 labels with explicit executor-version metadata."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.controller import agent_with_policy
from farm_agent.dataset import partition_axes, stable_partition
from farm_agent.execution_profiles import get_execution_profile
from farm_agent.unified_genome_v2 import (
    SCHEMA_VERSION, unified_genome_v2_from_dict, unified_policy_v2,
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
    args = parser.parse_args()
    payload = json.loads(args.population.read_text(encoding="utf-8"))
    if payload.get("policy_schema_version") != SCHEMA_VERSION:
        raise ValueError("population is not a unified_v2 population")
    rows = payload["rows"][:args.limit] if args.limit is not None else payload["rows"]
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    done = completed(args.output) if args.resume else set()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("a" if args.resume else "w", encoding="utf-8") as stream:
        for row in rows:
            genome_id = int(row["genome_id"])
            genome = unified_genome_v2_from_dict(row["genome"])
            policy = unified_policy_v2(genome)
            executor = get_execution_profile(genome.executor_profile)
            source_arm = str(row.get("source_arm", "unspecified"))

            def candidate(obs: dict[str, Any]) -> dict[str, list[Any]]:
                return agent_with_policy(obs, policy, executor)

            for opponent_name, opponent in opponents:
                for seed in range(args.start_seed, args.start_seed + args.seeds):
                    seats = (
                        (int(hashlib.sha256(
                            f"{genome_id}|{opponent_name}|{seed}".encode()
                        ).hexdigest()[:8], 16) % 2,)
                        if args.single_balanced_seat else (0, 1)
                    )
                    for seat in seats:
                        episode_id = f"v2_g{genome_id}__{opponent_name}__s{seed}__seat{seat}"
                        if episode_id in done:
                            continue
                        env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
                        env.run([candidate, opponent] if seat == 0 else [opponent, candidate])
                        own, rival = env.steps[-1][seat], env.steps[-1][1 - seat]
                        errors = sum(
                            bool(log[seat].get("stderr", ""))
                            for log in env.logs
                            if isinstance(log, list) and len(log) > seat
                        )
                        score, other = float(own.reward or 0.0), float(rival.reward or 0.0)
                        record = {
                            "episode_id": episode_id,
                            "policy_schema_version": SCHEMA_VERSION,
                            "executor_id": executor.profile_id,
                            "executor_version": executor.version,
                            "genome_id": genome_id,
                            "source_arm": source_arm,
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
                        stream.write(json.dumps(record, sort_keys=True) + "\n")
                        stream.flush()
                        print(json.dumps({"episode_id": episode_id, "score_difference": score - other, "errors": errors}))
    print(f"Labels saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
