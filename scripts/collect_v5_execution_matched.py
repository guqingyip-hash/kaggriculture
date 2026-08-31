"""Run an immutable V5-policy x executor matched manifest with factual traces."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_agent import compiled_strategy_agent
from farm_agent.execution_trace import ExecutionTrace
from farm_agent.staged_capacity_v5 import compile_staged_capacity_v5, staged_genome_v5_from_dict
from farm_agent.state import AgentState


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trace-output", type=Path, required=True)
    parser.add_argument("--limit", type=int, help="Run only a manifest prefix for a contract smoke.")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest.get("manifest_schema") != "v5_execution_matched_v1":
        raise ValueError("expected v5_execution_matched_v1")
    policies = {str(row["policy_id"]): row for row in manifest["policies"]}
    done: set[str] = set()
    if args.resume and args.output.exists():
        done = {json.loads(line)["episode_id"] for line in args.output.read_text(encoding="utf-8").splitlines() if line.strip()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.trace_output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("a" if args.resume else "w", encoding="utf-8") as labels, args.trace_output.open("a" if args.resume else "w", encoding="utf-8") as traces:
        jobs = manifest["jobs"][:args.limit] if args.limit else manifest["jobs"]
        for job in jobs:
            if job["episode_id"] in done:
                continue
            source = policies[str(job["policy_id"])]
            genome = staged_genome_v5_from_dict(source["genome"])
            strategy = compile_staged_capacity_v5(genome, executor_id=job["executor_profile"])
            trace = ExecutionTrace()
            daily_assets: list[dict] = []
            policy_agent = compiled_strategy_agent(strategy, execution_trace=trace)

            def observed_agent(obs: dict) -> dict:
                if int(obs.get("hour", 0)) == 0:
                    state = AgentState.from_observation(obs)
                    daily_assets.append({"day": state.day, "cash": state.money, "positions": len(state.positions)})
                return policy_agent(obs)

            env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": int(job["seed"])}, debug=False)
            env.run([observed_agent, "pass"])
            own = env.steps[-1][0]
            errors = sum(bool(log[0].get("stderr", "")) for log in env.logs if isinstance(log, list) and log)
            row = {
                **job,
                "label_schema": "v5_execution_matched_rollout_v1",
                "genome": source["genome"],
                "final_score": float(own.reward or 0.0),
                "agent_error_turns": errors,
                "environment_opponent": "pass",
            }
            labels.write(json.dumps(row, sort_keys=True) + "\n")
            labels.flush()
            traces.write(json.dumps({
                "trace_schema": "v5_execution_matched_trace_v1", "episode_id": row["episode_id"],
                "policy_id": row["policy_id"], "executor_profile": row["executor_profile"],
                "seed": row["seed"], "daily_assets": daily_assets,
                "scheduler_decisions": trace.summary(include_decisions=False),
            }, sort_keys=True) + "\n")
            traces.flush()
            print(json.dumps({"episode_id": row["episode_id"], "score": row["final_score"], "errors": errors}), flush=True)


if __name__ == "__main__":
    main()
