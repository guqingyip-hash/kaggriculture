"""Trace E2/E7 late PASS causes under fixed macro policies and frozen opponents.

This is an analysis-only experiment.  It never changes the executor.  The
report links environment-confirmed PASS events to the scheduler's own task
queue snapshot at the same decision step, so "more PASS" can be separated
into no work, unassigned work, and assigned-but-unrealized work.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_agent import compiled_strategy_agent
from farm_agent.execution_trace import ExecutionTrace
from farm_agent.staged_capacity_v5 import compile_staged_capacity_v5, staged_genome_v5_from_dict
from scripts.evaluate import RUNS_DIR, resolve_opponents
from scripts.evaluate_v5_execution_against_frozen_pool import FROZEN_NOTEBOOK_POOL, select_policies
from scripts.trace_action_value import trace_episode


DEFAULT_PROFILES = ("E2_transport_chain", "E7_guarded_late_chain")


def classify_late_pass(pass_row: dict, scheduler_row: dict | None) -> str:
    """Assign a mutually exclusive scheduler-aware reason to one late PASS."""
    if scheduler_row is None:
        return "missing_scheduler_trace"
    assigned = scheduler_row.get("assignments", [])
    unit = int(pass_row["unit"])
    own_assignment = next((row for row in assigned if int(row["unit"]) == unit), None)
    if own_assignment is not None:
        return "assigned_but_pass"
    if int(scheduler_row.get("generated_tasks", 0)) == 0:
        return "no_generated_task"
    if int(scheduler_row.get("assigned_tasks", 0)) == 0:
        return "tasks_generated_none_assigned"
    return f"unassigned_with_tasks:{pass_row.get('pass_detail') or 'unknown'}"


def trace_one(*, strategy, opponent, profile: str, seed: int, seat: int) -> dict:
    execution_trace = ExecutionTrace()
    focal = compiled_strategy_agent(strategy, execution_trace=execution_trace)
    env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
    env.run([focal, opponent] if seat == 0 else [opponent, focal])
    action_trace = trace_episode(env, seat, keep_trace=True)
    scheduler = {int(row["step"]): row for row in execution_trace.summary()["decisions"]}
    causes: Counter[str] = Counter()
    by_day: dict[str, Counter[str]] = defaultdict(Counter)
    examples = []
    for row in action_trace["trace"]:
        if row["category"] != "pass_avoidable" or int(row["day"]) < 15:
            continue
        scheduler_row = scheduler.get(int(row["step"]))
        cause = classify_late_pass(row, scheduler_row)
        causes[cause] += 1
        by_day[str(row["day"])][cause] += 1
        if len(examples) < 20:
            examples.append({
                **row,
                "root_cause": cause,
                "generated_tasks": scheduler_row.get("generated_tasks") if scheduler_row else None,
                "assigned_tasks": scheduler_row.get("assigned_tasks") if scheduler_row else None,
                "assignment_kinds": (
                    [item["kind"] for item in scheduler_row.get("assignments", [])]
                    if scheduler_row else []
                ),
            })
    final = env.steps[-1]
    own, rival = float(final[seat].reward or 0.0), float(final[1 - seat].reward or 0.0)
    errors = sum(bool(log[seat].get("stderr", "")) for log in env.logs if isinstance(log, list) and len(log) > seat)
    return {
        "profile": profile,
        "seed": seed,
        "seat": seat,
        "own_score": own,
        "score_difference": own - rival,
        "agent_error_turns": errors,
        "late_avoidable_passes": sum(causes.values()),
        "late_pass_root_causes": dict(sorted(causes.items())),
        "late_pass_root_causes_by_day": {day: dict(sorted(counter.items())) for day, counter in sorted(by_day.items())},
        "examples": examples,
        "scheduler_summary": execution_trace.summary(include_decisions=False),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("aggregate", type=Path)
    parser.add_argument("--profiles", nargs="+", default=list(DEFAULT_PROFILES))
    parser.add_argument("--opponents", nargs="+", default=list(FROZEN_NOTEBOOK_POOL))
    parser.add_argument("--policy-count", type=int, default=1)
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=57200)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    aggregate = json.loads(args.aggregate.read_text(encoding="utf-8"))
    policies = select_policies(aggregate["rows"], args.policy_count)
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    records = []
    for policy in policies:
        genome = staged_genome_v5_from_dict(policy["genome"])
        for profile in args.profiles:
            strategy = compile_staged_capacity_v5(genome, executor_id=profile)
            for opponent_name, opponent in opponents:
                for seed in range(args.start_seed, args.start_seed + args.seeds):
                    for seat in (0, 1):
                        record = trace_one(strategy=strategy, opponent=opponent, profile=profile, seed=seed, seat=seat)
                        record.update({"policy_id": policy["policy_id"], "opponent": opponent_name})
                        records.append(record)
                        print(json.dumps({"profile": profile, "opponent": opponent_name, "seed": seed, "seat": seat, "late_pass": record["late_avoidable_passes"], "errors": record["agent_error_turns"]}), flush=True)
    if any(row["agent_error_turns"] for row in records):
        raise RuntimeError("root-cause trace contains focal-agent errors")
    grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for row in records:
        grouped[row["profile"]].update(row["late_pass_root_causes"])
    report = {
        "schema": "e7_late_pass_root_cause_v1",
        "profiles": args.profiles,
        "opponents": args.opponents,
        "policy_count": args.policy_count,
        "seeds": args.seeds,
        "records": records,
        "aggregate_root_causes": {profile: dict(sorted(causes.items())) for profile, causes in sorted(grouped.items())},
        "interpretation": "Compare E7 with E2 by root-cause counts, not raw PASS alone. This is descriptive evidence for the next bounded repair, not promotion evidence.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "aggregate_root_causes": report["aggregate_root_causes"]}, indent=2))


if __name__ == "__main__":
    main()
