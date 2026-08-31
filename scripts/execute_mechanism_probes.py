"""Run bounded macro/execution mechanism probes in the real environment."""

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
from farm_agent.execution_genome import execution_genome_from_dict
from farm_agent.execution_profiles import execution_profile_from_genome
from farm_agent.staged_capacity_v5 import compile_staged_capacity_v5, staged_genome_v5_from_dict


def _run_episode(*, strategy, seed: int, executor_override: object | None = None) -> tuple[float, int]:
    agent = compiled_strategy_agent(strategy, executor_override=executor_override)
    env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
    env.run([agent, "pass"])
    final = env.steps[-1][0]
    errors = sum(bool(log[0].get("stderr", "")) for log in env.logs if isinstance(log, list) and log)
    return float(final.reward or 0.0), errors


def _macro_records(payload: dict, *, seeds: range) -> list[dict]:
    if payload.get("kind") != "llm_eto_macro_probes":
        raise ValueError("expected llm_eto_macro_probes")
    records = []
    for row in payload.get("rows", []):
        strategy = compile_staged_capacity_v5(staged_genome_v5_from_dict(row["genome"]), executor_id="E2_transport_chain")
        for seed in seeds:
            own_score, errors = _run_episode(strategy=strategy, seed=seed)
            records.append({
                "probe_kind": "macro", "candidate_id": f"macro_{row['genome_id']}",
                "is_control": int(row["genome_id"]) == 0, "seed": seed,
                "own_score": own_score, "agent_error_turns": errors,
                "source_arm": row["source_arm"], "mechanism_id": row["mechanism_id"],
                "varied_gene": row["varied_gene"], "varied_value": row["varied_value"],
                "genome": row["genome"], "executor_id": "E2_transport_chain",
            })
            print(json.dumps({"kind": "macro", "candidate": row["genome_id"], "seed": seed, "own": own_score, "errors": errors}), flush=True)
    return records


def _execution_records(payload: dict, *, seeds: range) -> list[dict]:
    if payload.get("kind") != "llm_eto_execution_probes":
        raise ValueError("expected llm_eto_execution_probes")
    fixed = staged_genome_v5_from_dict(payload["fixed_macro_policy"])
    records = []
    for row in payload.get("rows", []):
        profile_id = f"mechanism_probe_execution_{row['execution_id']}"
        executor = execution_profile_from_genome(execution_genome_from_dict(row["genome"]), profile_id=profile_id)
        strategy = compile_staged_capacity_v5(fixed, executor_id="E2_transport_chain")
        for seed in seeds:
            own_score, errors = _run_episode(strategy=strategy, seed=seed, executor_override=executor)
            records.append({
                "probe_kind": "execution", "candidate_id": f"execution_{row['execution_id']}",
                "is_control": int(row["execution_id"]) == 0, "seed": seed,
                "own_score": own_score, "agent_error_turns": errors,
                "source_arm": row["source_arm"], "mechanism_id": row["mechanism_id"],
                "varied_gene": row["varied_gene"], "varied_value": row["varied_value"],
                "genome": row["genome"], "executor_id": profile_id,
            })
            print(json.dumps({"kind": "execution", "candidate": row["execution_id"], "seed": seed, "own": own_score, "errors": errors}), flush=True)
    return records


def summarize(records: list[dict]) -> list[dict]:
    controls = {(row["probe_kind"], int(row["seed"])): float(row["own_score"]) for row in records if row["is_control"]}
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in records:
        grouped[row["candidate_id"]].append(row)
    summaries = []
    for candidate_id, rows in sorted(grouped.items()):
        deltas = [float(row["own_score"]) - controls[(row["probe_kind"], int(row["seed"]))] for row in rows]
        exemplar = rows[0]
        summaries.append({
            "candidate_id": candidate_id, "probe_kind": exemplar["probe_kind"], "is_control": exemplar["is_control"],
            "mechanism_id": exemplar["mechanism_id"], "varied_gene": exemplar["varied_gene"], "varied_value": exemplar["varied_value"],
            "episodes": len(rows), "mean_own_score": mean(float(row["own_score"]) for row in rows),
            "mean_delta_vs_control": mean(deltas), "positive_delta_fraction": sum(delta > 0 for delta in deltas) / len(deltas),
            "worst_delta_vs_control": min(deltas), "agent_error_turns": sum(int(row["agent_error_turns"]) for row in rows),
        })
    return summaries


def execute_probe_files(
    *, macro_probes: Path | None, execution_probes: Path | None,
    seeds_count: int, start_seed: int,
) -> dict:
    """Execute one bounded, matched probe panel and return its report payload."""
    if not macro_probes and not execution_probes:
        raise ValueError("provide macro_probes and/or execution_probes")
    if seeds_count < 2:
        raise ValueError("seeds_count must be at least 2 for a matched probe")
    seeds = range(start_seed, start_seed + seeds_count)
    records, sources = [], {}
    if macro_probes:
        payload = json.loads(macro_probes.read_text(encoding="utf-8"))
        records.extend(_macro_records(payload, seeds=seeds))
        sources["macro_probes"] = str(macro_probes.resolve())
    if execution_probes:
        payload = json.loads(execution_probes.read_text(encoding="utf-8"))
        records.extend(_execution_records(payload, seeds=seeds))
        sources["execution_probes"] = str(execution_probes.resolve())
    return {
        "schema": "mechanism_probe_rollout_v1", "sources": sources, "seeds": list(seeds),
        "records": records, "candidate_summaries": summarize(records),
        "gate": "Exploratory signal only: require zero errors, positive mean control delta, >=60% positive paired seeds, and held-out validation before promotion.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--macro-probes", type=Path)
    parser.add_argument("--execution-probes", type=Path)
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--start-seed", type=int, default=58000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = execute_probe_files(
            macro_probes=args.macro_probes, execution_probes=args.execution_probes,
            seeds_count=args.seeds, start_seed=args.start_seed,
        )
    except ValueError as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(args.output.resolve()),
        "candidates": len(report["candidate_summaries"]),
        "episodes": len(report["records"]),
    }, indent=2))


if __name__ == "__main__":
    main()
