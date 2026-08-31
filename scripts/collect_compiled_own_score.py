"""Evaluate one committed macro route per episode by own terminal cash.

The optional daily-context file is for later context-aware ETO research. It
does not alter policy behaviour or the terminal-cash label used by V1--V3.
"""

import argparse
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_agent import compiled_strategy_agent
from farm_agent.strategy_compiler import compile_strategy
from farm_agent.telemetry import observation_features, town_signature
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("--seeds", type=int, default=4)
    parser.add_argument("--start-seed", type=int, default=43000)
    parser.add_argument("--limit", type=int, help="Evaluate only the first N population rows.")
    parser.add_argument(
        "--genome-ids", type=int, nargs="+",
        help="Evaluate only these genome ids; safe for repairing a small interrupted tail.",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--daily-context-output",
        type=Path,
        help="Optional JSONL output with one decision-time context per in-game day.",
    )
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.daily_context_output and args.resume:
        parser.error("--daily-context-output cannot currently be combined with --resume")
    return args


def main() -> None:
    args = arguments()
    payload = json.loads(args.population.read_text(encoding="utf-8"))
    rows = payload["rows"][:args.limit] if args.limit is not None else payload["rows"]
    if args.genome_ids:
        requested = set(args.genome_ids)
        rows = [row for row in rows if int(row["genome_id"]) in requested]
        found = {int(row["genome_id"]) for row in rows}
        missing = requested - found
        if missing:
            raise ValueError(f"unknown genome ids requested: {sorted(missing)}")
    done = set()
    if args.resume and args.output.exists():
        done = {
            json.loads(line)["episode_id"]
            for line in args.output.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.daily_context_output:
        args.daily_context_output.parent.mkdir(parents=True, exist_ok=True)

    context_stream = args.daily_context_output.open("w", encoding="utf-8") if args.daily_context_output else None
    try:
        with args.output.open("a" if args.resume else "w", encoding="utf-8") as label_stream:
            for row in rows:
                genome = replace(
                    unified_genome_v2_from_dict(row["genome"]),
                    executor_profile="E2_transport_chain",
                )
                strategy = compile_strategy(genome, executor_id="E2_transport_chain")
                policy_agent = compiled_strategy_agent(strategy)
                for seed in range(args.start_seed, args.start_seed + args.seeds):
                    episode_id = f"own_g{row['genome_id']}__s{seed}"
                    if episode_id in done:
                        continue
                    daily_contexts: list[dict[str, Any]] = []

                    def candidate(obs: dict[str, Any]) -> dict[str, list[Any]]:
                        if int(obs.get("hour", 0)) == 0:
                            daily_contexts.append(observation_features(obs))
                        return policy_agent(obs)

                    env = make(
                        "kaggriculture",
                        configuration={"episodeSteps": 720, "seed": seed},
                        debug=False,
                    )
                    env.run([candidate, "pass"])
                    own = env.steps[-1][0]
                    errors = sum(
                        bool(log[0].get("stderr", ""))
                        for log in env.logs
                        if isinstance(log, list) and log
                    )
                    record = {
                        "episode_id": episode_id,
                        "policy_schema_version": "compiled_v2_own_score",
                        "executor_id": "E2_transport_chain",
                        "environment_opponent": "pass",
                        "genome_id": row["genome_id"],
                        "source_arm": row.get("source_arm", "unspecified"),
                        "genome": asdict(genome),
                        "seed": seed,
                        "final_score": float(own.reward or 0.0),
                        "agent_error_turns": errors,
                        "strategy_description": strategy.describe(),
                    }
                    label_stream.write(json.dumps(record, sort_keys=True) + "\n")
                    label_stream.flush()
                    if context_stream:
                        for context in daily_contexts:
                            context_stream.write(json.dumps({
                                "episode_id": episode_id,
                                "genome_id": row["genome_id"],
                                "source_arm": row.get("source_arm", "unspecified"),
                                "seed": seed,
                                "final_score": record["final_score"],
                                "town_signature": town_signature({"town": {"unlocked_shops": context["town_shops"]}}),
                                "context": context,
                            }, sort_keys=True) + "\n")
                        context_stream.flush()
                    print(json.dumps({"episode_id": episode_id, "score": record["final_score"], "errors": errors}))
    finally:
        if context_stream:
            context_stream.close()


if __name__ == "__main__":
    main()
