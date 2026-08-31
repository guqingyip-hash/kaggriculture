"""Collect V5 staged-capacity macro labels under a fixed executor."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_agent import compiled_strategy_agent
from farm_agent.route_contract import asset_snapshot
from farm_agent.staged_capacity_v5 import compile_staged_capacity_v5, staged_genome_v5_from_dict
from farm_agent.state import AgentState


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--start-seed", type=int, default=52000)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    population = json.loads(args.population.read_text(encoding="utf-8"))
    if population.get("schema_version") != "staged_capacity_v5":
        raise ValueError("expected staged_capacity_v5 population")
    rows = population["rows"][:args.limit] if args.limit else population["rows"]
    done = set()
    if args.resume and args.output.exists():
        done = {json.loads(line)["episode_id"] for line in args.output.read_text(encoding="utf-8").splitlines() if line.strip()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("a" if args.resume else "w", encoding="utf-8") as stream:
        for row in rows:
            genome = staged_genome_v5_from_dict(row["genome"])
            strategy = compile_staged_capacity_v5(genome)
            for seed in range(args.start_seed, args.start_seed + args.seeds):
                episode_id = f"v5_g{row['genome_id']}__s{seed}"
                if episode_id in done:
                    continue
                daily_assets = []
                agent = compiled_strategy_agent(strategy)
                def observed(obs: dict) -> dict:
                    if int(obs.get("hour", 0)) == 0:
                        daily_assets.append(asdict(asset_snapshot(AgentState.from_observation(obs))))
                    return agent(obs)
                env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
                env.run([observed, "pass"])
                own = env.steps[-1][0]
                errors = sum(bool(log[0].get("stderr", "")) for log in env.logs if isinstance(log, list) and log)
                record = {"episode_id": episode_id, "policy_schema_version": "compiled_v5_staged_capacity_own_score",
                          "executor_id": "E2_transport_chain", "environment_opponent": "pass", "genome_id": row["genome_id"],
                          "source_arm": row["source_arm"], "capacity_band": row["capacity_band"], "genome": row["genome"],
                          "seed": seed, "final_score": float(own.reward or 0.0), "agent_error_turns": errors,
                          "daily_assets": daily_assets, "strategy_description": strategy.describe()}
                stream.write(json.dumps(record, sort_keys=True) + "\n")
                stream.flush()
                print(json.dumps({"episode_id": episode_id, "score": record["final_score"], "errors": errors}))


if __name__ == "__main__":
    main()
