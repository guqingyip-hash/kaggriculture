"""Matched V5 executor evaluation against all frozen notebook opponents."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean
import sys

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_agent import compiled_strategy_agent
from farm_agent.staged_capacity_v5 import compile_staged_capacity_v5, staged_genome_v5_from_dict
from scripts.evaluate import RUNS_DIR, resolve_opponents
from scripts.trace_action_value import trace_episode


FROZEN_NOTEBOOK_POOL = (
    "frozen_notebook_public_state",
    "frozen_notebook_shop_guard",
    "frozen_notebook_v16_premium_market",
    "frozen_notebook_v17_market_storage",
    "frozen_notebook_v20_adaptive_multiroute",
    "frozen_notebook_v21_route_portfolio",
)
DEFAULT_PROFILES = ("E2_transport_chain", "E5_value_gated_chain", "E7_guarded_late_chain")


def select_policies(rows: list[dict], count: int) -> list[dict]:
    ranked = sorted(rows, key=lambda row: (float(row["risk_adjusted_score"]), float(row["mean_score"])), reverse=True)
    selected, seen = [], set()
    for row in ranked:
        signature = json.dumps(row["genome"], sort_keys=True)
        if signature in seen:
            continue
        seen.add(signature)
        selected.append(row)
        if len(selected) == count:
            break
    if len(selected) != count:
        raise ValueError("not enough distinct V5 policies")
    return selected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("aggregate", type=Path)
    parser.add_argument("--profiles", nargs="+", default=list(DEFAULT_PROFILES))
    parser.add_argument("--opponents", nargs="+", default=list(FROZEN_NOTEBOOK_POOL))
    parser.add_argument("--policy-count", type=int, default=3)
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=57100)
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
                        focal = compiled_strategy_agent(strategy)
                        env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
                        env.run([focal, opponent] if seat == 0 else [opponent, focal])
                        final = env.steps[-1]
                        trace = trace_episode(env, seat, keep_trace=False)
                        own, rival = float(final[seat].reward or 0.0), float(final[1-seat].reward or 0.0)
                        errors = sum(bool(log[seat].get("stderr", "")) for log in env.logs if isinstance(log, list) and len(log) > seat)
                        row = {
                            "policy_id": policy["policy_id"], "genome_id": policy["genome_id"],
                            "executor_profile": profile, "opponent": opponent_name,
                            "seed": seed, "seat": seat, "own_score": own,
                            "opponent_score": rival, "score_difference": own-rival,
                            "agent_error_turns": errors,
                            "productive_share": trace["productive_share"],
                            "pass_avoidable_share": trace["pass_avoidable_share"],
                            "productive_confirmed": trace["productive_confirmed"],
                            "logistics_confirmed": trace["logistics_confirmed"],
                            "by_phase": trace["by_phase"],
                        }
                        records.append(row)
                        print(json.dumps({"profile": profile, "opponent": opponent_name, "seed": seed, "seat": seat, "own": own, "margin": own-rival, "errors": errors}), flush=True)
    if any(row["agent_error_turns"] for row in records):
        raise RuntimeError("execution evaluation contains focal-agent errors")
    baseline = args.profiles[0]
    baseline_scores = {(row["policy_id"], row["opponent"], row["seed"], row["seat"]): row for row in records if row["executor_profile"] == baseline}
    summaries = []
    for profile in args.profiles:
        group = [row for row in records if row["executor_profile"] == profile]
        deltas = [row["own_score"] - baseline_scores[(row["policy_id"], row["opponent"], row["seed"], row["seat"])]["own_score"] for row in group]
        margin_deltas = [row["score_difference"] - baseline_scores[(row["policy_id"], row["opponent"], row["seed"], row["seat"])]["score_difference"] for row in group]
        summaries.append({
            "executor_profile": profile, "games": len(group),
            "mean_own_score": mean(row["own_score"] for row in group),
            "mean_score_difference": mean(row["score_difference"] for row in group),
            "mean_own_delta_vs_baseline": mean(deltas),
            "mean_margin_delta_vs_baseline": mean(margin_deltas),
            "positive_own_delta_fraction": sum(delta > 0 for delta in deltas) / len(deltas),
            "positive_margin_delta_fraction": sum(delta > 0 for delta in margin_deltas) / len(margin_deltas),
            "worst_own_delta_vs_baseline": min(deltas),
            "mean_productive_share": mean(row["productive_share"] for row in group),
            "mean_pass_avoidable_share": mean(row["pass_avoidable_share"] for row in group),
        })
    report = {
        "schema": "v5_frozen_execution_matched_v1", "baseline": baseline,
        "policies": [{"policy_id": row["policy_id"], "genome_id": row["genome_id"], "risk_adjusted_score": row["risk_adjusted_score"]} for row in policies],
        "opponents": args.opponents, "profiles": args.profiles,
        "records": records, "summaries": summaries,
        "gate": "A candidate requires positive mean own and margin deltas, >=60% positive paired deltas, zero errors, and no severe lower-tail collapse.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "summaries": summaries}, indent=2))


if __name__ == "__main__":
    main()
