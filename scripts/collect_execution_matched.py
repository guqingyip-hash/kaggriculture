"""Run an immutable Policy x Executor matched manifest."""

from __future__ import annotations

import argparse
from contextlib import nullcontext
from dataclasses import asdict
import json
import os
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
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--trace-output", type=Path,
        help="Optional factual execution summaries; does not change actions.",
    )
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest.get("manifest_schema") != "execution_matched_v1":
        raise ValueError("expected execution_matched_v1 manifest")
    jobs = manifest["jobs"][:args.limit] if args.limit else manifest["jobs"]
    policies = {str(row["policy_id"]): row for row in manifest["policies"]}
    done: set[str] = set()
    if args.resume and args.output.exists():
        existing_rows = [
            json.loads(line)
            for line in args.output.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        existing_ids = [str(row["episode_id"]) for row in existing_rows]
        if len(existing_ids) != len(set(existing_ids)):
            raise ValueError(
                "output contains duplicate episode ids; move it aside or repair "
                "the file before resuming"
            )
        done = set(existing_ids)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.trace_output:
        args.trace_output.parent.mkdir(parents=True, exist_ok=True)
    lock_path = args.output.with_suffix(args.output.suffix + ".lock")
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        stale = False
        try:
            owner_pid = int(lock_path.read_text(encoding="utf-8").strip())
            os.kill(owner_pid, 0)
        except (FileNotFoundError, ProcessLookupError, ValueError, OSError):
            stale = True
        if not stale:
            raise RuntimeError(
                f"collector lock already exists: {lock_path}; another collector may be running"
            ) from exc
        lock_path.unlink(missing_ok=True)
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.write(lock_fd, str(os.getpid()).encode("ascii"))
    try:
        mode = "a" if args.resume else "w"
        trace_mode = "a" if args.resume else "w"
        with args.output.open(mode, encoding="utf-8") as stream, (
            args.trace_output.open(trace_mode, encoding="utf-8") if args.trace_output else nullcontext()
        ) as trace_stream:
            for job in jobs:
                if job["episode_id"] in done:
                    continue
                source = policies[str(job["policy_id"])]
                genome = unified_genome_v2_from_dict(source["genome"])
                strategy = compile_strategy(genome, executor_id=job["executor_profile"])
                trace = ExecutionTrace() if args.trace_output else None
                contract = build_route_contract(strategy)
                milestones = {milestone.day: milestone for milestone in contract}
                daily_assets, milestone_evaluations = [], []
                policy_agent = compiled_strategy_agent(strategy, execution_trace=trace)

                def observed_agent(obs: dict) -> dict:
                    if args.trace_output and int(obs.get("hour", 0)) == 0:
                        state = AgentState.from_observation(obs)
                        snapshot = asset_snapshot(state)
                        daily_assets.append(asdict(snapshot))
                        milestone = milestones.get(state.day)
                        if milestone is not None:
                            milestone_evaluations.append(evaluate_milestone(milestone, snapshot))
                    return policy_agent(obs)

                env = make(
                    "kaggriculture",
                    configuration={"episodeSteps": 720, "seed": int(job["seed"])},
                    debug=False,
                )
                env.run([observed_agent, "pass"])
                own = env.steps[-1][0]
                errors = sum(
                    bool(log[0].get("stderr", ""))
                    for log in env.logs
                    if isinstance(log, list) and log
                )
                row = {
                    **job,
                    "label_schema": "execution_matched_rollout_v1",
                    "genome": asdict(genome),
                    "final_score": float(own.reward or 0.0),
                    "agent_error_turns": errors,
                    "environment_opponent": "pass",
                    "domain_key": manifest["domains"][job["executor_profile"]],
                }
                stream.write(json.dumps(row, sort_keys=True) + "\n")
                stream.flush()
                if args.trace_output and trace is not None:
                    trace_stream.write(json.dumps({
                        "trace_schema": "execution_matched_trace_v1",
                        "episode_id": row["episode_id"],
                        "policy_id": row["policy_id"],
                        "executor_profile": row["executor_profile"],
                        "seed": row["seed"],
                        "domain_key": row["domain_key"],
                        "scheduler_decisions": trace.summary(include_decisions=False),
                        "replay_outcomes": trace_episode(env, 0, keep_trace=False),
                        "daily_assets": daily_assets,
                        "milestone_evaluations": milestone_evaluations,
                    }, sort_keys=True) + "\n")
                    trace_stream.flush()
                print(json.dumps({
                    "episode_id": row["episode_id"],
                    "score": row["final_score"],
                    "errors": errors,
                }))
    finally:
        os.close(lock_fd)
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    main()
