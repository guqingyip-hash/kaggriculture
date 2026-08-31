"""Collect public day-level asset traces for one compiled route vs one opponent.

This is benchmark observation, not policy imitation: it records only the same
public opponent farm state visible to the focal agent during an episode.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_agent import compiled_strategy_agent
from farm_agent.telemetry import observation_features
from farm_agent.strategy_compiler import compile_strategy
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict
from scripts.evaluate import RUNS_DIR, resolve_opponents


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--genome-id", type=int, required=True)
    parser.add_argument("--opponents", nargs="+", required=True)
    parser.add_argument("--seed", type=int, default=48000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    rows = [row for row in dataset["rows"] if int(row["genome_id"]) == args.genome_id]
    if len(rows) != 1:
        raise ValueError(f"expected one genome_id={args.genome_id}")
    source = rows[0]
    genome = replace(unified_genome_v2_from_dict(source["genome"]), executor_profile="E2_transport_chain")
    strategy = compile_strategy(genome, executor_id="E2_transport_chain")
    episodes = []

    for opponent_name, opponent_spec in resolve_opponents(args.opponents, RUNS_DIR / "opponents"):
        for seat in (0, 1):
            daily: list[dict] = []
            candidate = compiled_strategy_agent(strategy)

            def observed_agent(obs: dict) -> dict:
                if int(obs.get("hour", 0)) == 0:
                    daily.append(observation_features(obs))
                return candidate(obs)

            env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": args.seed}, debug=False)
            env.run([observed_agent, opponent_spec] if seat == 0 else [opponent_spec, observed_agent])
            final = env.steps[-1]
            own, opponent = final[seat], final[1 - seat]
            errors = sum(
                bool(logs[seat].get("stderr", ""))
                for logs in env.logs if isinstance(logs, list) and len(logs) > seat
            )
            episodes.append({
                "opponent": opponent_name, "seed": args.seed, "seat": seat,
                "own_score": float(own.reward or 0.0), "opponent_score": float(opponent.reward or 0.0),
                "score_difference": float(own.reward or 0.0) - float(opponent.reward or 0.0),
                "agent_error_turns": errors, "daily_public_observations": daily,
            })
            print(json.dumps({"opponent": opponent_name, "seat": seat, "own_score": float(own.reward or 0.0), "opponent_score": float(opponent.reward or 0.0), "errors": errors}))

    report = {
        "trace_schema": "compiled_competitive_public_trace_v1",
        "claim_boundary": "Opponent values are public observations only; this trace is not an imitation dataset.",
        "dataset": str(args.dataset.resolve()), "genome_id": args.genome_id,
        "genome": asdict(genome), "strategy": strategy.describe(), "episodes": episodes,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "episodes": len(episodes), "errors": sum(row["agent_error_turns"] for row in episodes)}))


if __name__ == "__main__":
    main()
