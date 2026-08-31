"""Analysis-only trace for one compiled strategy episode.

It combines scheduler-decision facts, replay-confirmed action outcomes, and
explicitly modelled route milestones.  It does not alter the selected policy
or executor.
"""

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
from farm_agent.execution_trace import ExecutionTrace
from farm_agent.route_contract import asset_snapshot, build_route_contract, evaluate_milestone
from farm_agent.state import AgentState
from farm_agent.strategy_compiler import compile_strategy
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict
from scripts.trace_action_value import trace_episode


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("--genome-id", type=int, required=True)
    parser.add_argument("--seed", type=int, default=50000)
    parser.add_argument("--executor", default="E2_transport_chain")
    parser.add_argument("--episode-steps", type=int, default=720)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.population.read_text(encoding="utf-8"))
    rows = [row for row in payload["rows"] if int(row["genome_id"]) == args.genome_id]
    if len(rows) != 1:
        raise ValueError(f"expected one row for genome_id={args.genome_id}")
    genome = unified_genome_v2_from_dict(rows[0]["genome"])
    strategy = compile_strategy(genome, executor_id=args.executor)
    contract = build_route_contract(strategy)
    due = {milestone.day: milestone for milestone in contract}
    trace = ExecutionTrace()
    daily_assets: list[dict] = []
    milestone_evaluations: list[dict] = []
    agent = compiled_strategy_agent(strategy, execution_trace=trace)

    def observed_agent(obs: dict) -> dict:
        if int(obs.get("hour", 0)) == 0:
            state = AgentState.from_observation(obs)
            snapshot = asset_snapshot(state)
            daily_assets.append(asdict(snapshot))
            milestone = due.get(state.day)
            if milestone is not None:
                milestone_evaluations.append(evaluate_milestone(milestone, snapshot))
        return agent(obs)

    if args.episode_steps < 2 or args.episode_steps > 720:
        parser.error("--episode-steps must be in [2, 720]")
    env = make(
        "kaggriculture",
        configuration={"episodeSteps": args.episode_steps, "seed": args.seed},
        debug=False,
    )
    env.run([observed_agent, "pass"])
    report = {
        "trace_schema": "compiled_execution_trace_v1",
        "population": str(args.population.resolve()),
        "genome_id": args.genome_id,
        "seed": args.seed,
        "executor": args.executor,
        "episode_steps": args.episode_steps,
        "strategy": strategy.describe(),
        "route_contract": [asdict(item) for item in contract],
        "daily_assets": daily_assets,
        "milestone_evaluations": milestone_evaluations,
        "scheduler_decisions": trace.summary(),
        "replay_outcomes": trace_episode(env, 0, keep_trace=False),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(args.output.resolve()),
        "score": report["replay_outcomes"]["final_score"],
        "milestones": len(milestone_evaluations),
        "decision_steps": report["scheduler_decisions"]["decision_steps"],
    }))


if __name__ == "__main__":
    main()
