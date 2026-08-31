"""Validate selected compiled V2 genomes against real frozen opponents.

Unlike the V4 collection, this produces competitive score differences and
both-seat outcomes.  It is intentionally a small, explicit gate; use a larger
seed/opponent panel only after its smoke has no agent errors.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys
import time

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_agent import compiled_strategy_agent
from farm_agent.strategy_compiler import compile_strategy
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict
from scripts.evaluate import RUNS_DIR, resolve_opponents


def play(genome_row: dict, opponent_name: str, opponent_spec: str, seed: int, seat: int) -> dict:
    genome = replace(unified_genome_v2_from_dict(genome_row["genome"]), executor_profile="E2_transport_chain")
    candidate = compiled_strategy_agent(compile_strategy(genome, executor_id="E2_transport_chain"))
    environment = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
    started = time.perf_counter()
    environment.run([candidate, opponent_spec] if seat == 0 else [opponent_spec, candidate])
    elapsed = time.perf_counter() - started
    final = environment.steps[-1]
    own, opponent = final[seat], final[1 - seat]
    errors = sum(
        bool(logs[seat].get("stderr", ""))
        for logs in environment.logs if isinstance(logs, list) and len(logs) > seat
    )
    return {
        "genome_id": int(genome_row["genome_id"]),
        "source_arm": genome_row.get("source_arm", "unspecified"),
        "genome": asdict(genome),
        "opponent": opponent_name, "seed": seed, "seat": seat,
        "score": float(own.reward or 0.0), "opponent_score": float(opponent.reward or 0.0),
        "score_difference": float(own.reward or 0.0) - float(opponent.reward or 0.0),
        "outcome": "win" if own.reward > opponent.reward else "loss" if own.reward < opponent.reward else "tie",
        "status": str(own.status), "agent_error_turns": errors,
        "elapsed_seconds": round(elapsed, 6),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--genome-ids", type=int, nargs="+", required=True)
    parser.add_argument("--opponents", nargs="+", required=True)
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=48000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.dataset.read_text(encoding="utf-8"))
    by_id = {int(row["genome_id"]): row for row in data["rows"]}
    missing = set(args.genome_ids) - set(by_id)
    if missing:
        raise ValueError(f"genome ids absent from dataset: {sorted(missing)}")
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    records = []
    for genome_id in args.genome_ids:
        for opponent_name, opponent_spec in opponents:
            for seed in range(args.start_seed, args.start_seed + args.seeds):
                for seat in (0, 1):
                    record = play(by_id[genome_id], opponent_name, opponent_spec, seed, seat)
                    records.append(record)
                    print(json.dumps({key: record[key] for key in ("genome_id", "opponent", "seed", "seat", "score_difference", "outcome", "agent_error_turns")}))
    errors = sum(int(row["agent_error_turns"]) for row in records)
    summary = {
        "kind": "compiled_route_competitive_validation_v1",
        "dataset": str(args.dataset.resolve()), "records": records,
        "games": len(records), "agent_error_turns": errors,
        "guardrail": "Small matched gate only; do not infer a robust win rate from one seed.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "games": len(records), "agent_error_turns": errors}))


if __name__ == "__main__":
    main()
