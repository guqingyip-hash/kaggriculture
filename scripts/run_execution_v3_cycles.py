"""Resumable 20-cycle, execution-only evolutionary experiment.

Macro policies are frozen in a panel file.  Each round evaluates the same V3
execution population against every panel policy, keeps an E2 control, trains a
transparent score surrogate after real labels exist, then mutates/crosses only
the execution genome for the next round.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import random
import subprocess
import sys
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.execution_genome import (
    crossover_execution_genome_v3, execution_genome_v3_from_dict,
    mutate_execution_genome_v3, random_execution_genome_v3,
)
from farm_agent.execution_surrogate_v3 import fit_bundle, predict


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _initial_population(size: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    return [{
        "execution_genome_id": index,
        "source_arm": "execution_v3_random_initialization",
        "generation": 0,
        "execution_genome": asdict(random_execution_genome_v3(rng)),
    } for index in range(size)]


def _next_population(
    rows: list[dict], labels: list[dict], *, seed: int, surrogate: dict | None = None,
) -> list[dict]:
    scores: dict[str, list[float]] = {}
    for label in labels:
        scores.setdefault(str(label["execution_genome_id"]), []).append(float(label["final_score"]))
    ranked = sorted(rows, key=lambda row: mean(scores.get(str(row["execution_genome_id"]), [-float("inf")])), reverse=True)
    # Keep the top quarter.  A hard minimum of four made a four-candidate
    # smoke test retain the entire population and therefore test no mutation
    # or surrogate path at all.
    elite_count = max(1, len(rows) // 4)
    elites = ranked[:elite_count]
    rng = random.Random(seed)
    result: list[dict] = []
    next_generation = int(rows[0].get("generation", 0)) + 1
    for index, row in enumerate(elites):
        result.append({
            **row,
            "execution_genome_id": index,
            "source_arm": "execution_v3_elite",
            "generation": next_generation,
        })

    def child_from_elites() -> tuple[object, str]:
        parent = execution_genome_v3_from_dict(rng.choice(elites)["execution_genome"])
        if rng.random() < 0.25:
            return random_execution_genome_v3(rng), "execution_v3_random_exploration"
        elif rng.random() < 0.45:
            other = execution_genome_v3_from_dict(rng.choice(elites)["execution_genome"])
            return mutate_execution_genome_v3(crossover_execution_genome_v3(parent, other, rng), rng), "execution_v3_crossover_mutation"
        return mutate_execution_genome_v3(parent, rng), "execution_v3_local_mutation"

    # Random quota is never filtered: it gives later models genuine negative
    # examples and prevents a still-imperfect surrogate from sealing off an
    # unknown but useful execution mode.
    random_quota = max(1, len(rows) // 5)
    while len(result) < min(len(rows), elite_count + random_quota):
        child = random_execution_genome_v3(rng)
        result.append({
            "execution_genome_id": len(result), "source_arm": "execution_v3_random_exploration",
            "generation": next_generation,
            "execution_genome": asdict(child),
        })

    remaining = len(rows) - len(result)
    if surrogate is None:
        selected = [child_from_elites() for _ in range(remaining)]
    else:
        # A 3x proposal pool lets the learned model save rollout budget without
        # replacing real validation.  R2 is still every selected candidate.
        proposal_pool = [child_from_elites() for _ in range(max(remaining * 3, remaining))]
        selected = sorted(
            proposal_pool,
            key=lambda item: predict(surrogate["regression"], asdict(item[0])),
            reverse=True,
        )[:remaining]
        selected = [(genome, f"execution_v3_surrogate_prefilter:{arm}") for genome, arm in selected]
    for child, arm in selected:
        result.append({
            "execution_genome_id": len(result), "source_arm": arm,
            "generation": next_generation,
            "execution_genome": asdict(child),
        })
    return result


def _surrogate_checkpoint(labels: list[dict], path: Path) -> None:
    """Fit a real-label V3.1 model; never blend macro and execution domains."""
    artifact = fit_bundle(labels)
    artifact["candidate_count"] = len({str(row["execution_genome_id"]) for row in labels})
    _write_json(path, artifact)


def _refresh_research_snapshot(output_dir: Path) -> None:
    """Derive a canonical dataset after a completed cycle without mutating labels."""
    command = [
        sys.executable,
        str(ROOT / "scripts" / "build_research_data_lake.py"),
        str(output_dir),
        "--output-dir", str(output_dir / "research_data_snapshot"),
    ]
    subprocess.run(command, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("macro_panels", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--cycles", type=int, default=20)
    parser.add_argument("--population-size", type=int, default=48)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    panels = json.loads(args.macro_panels.read_text(encoding="utf-8"))
    if panels.get("schema") != "execution_v3_macro_panels_v1" or not panels.get("panels"):
        raise ValueError("expected a non-empty execution_v3_macro_panels_v1 file")
    state_path = args.output_dir / "loop_state.json"
    if args.resume and state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
    else:
        state = {"schema": "execution_v3_cycle_loop_v1", "iteration": 0, "status": "running", "completed": []}
    population = state.get("population") or _initial_population(args.population_size, 91000)
    while int(state["iteration"]) < args.cycles:
        iteration = int(state["iteration"])
        cycle_dir = args.output_dir / f"cycle_{iteration:03d}"
        population_path = cycle_dir / "population.json"
        _write_json(population_path, {"population_schema": "execution_genome_v3_population_v1", "rows": population})
        all_labels = []
        for panel in panels["panels"]:
            macro_path = cycle_dir / f"{panel['macro_policy_id']}.json"
            labels_path = cycle_dir / f"{panel['macro_policy_id']}_labels.jsonl"
            _write_json(macro_path, {"genome": panel["genome"]})
            command = [sys.executable, str(ROOT / "scripts" / "collect_execution_v3_rollouts.py"), str(macro_path), str(population_path), "--opponents", "pass", "--seeds", str(args.seeds), "--start-seed", str(93000 + iteration * 100), "--workers", str(args.workers), "--output", str(labels_path), "--resume"]
            subprocess.run(command, check=True)
            all_labels.extend(json.loads(line) for line in labels_path.read_text(encoding="utf-8").splitlines() if line.strip())
        if any(int(row["agent_error_turns"]) for row in all_labels):
            state.update({"status": "paused", "reason": "agent_error_turns", "iteration": iteration})
            _write_json(state_path, state)
            raise RuntimeError("execution cycle paused: Agent errors in real rollout labels")
        # A smoke run deliberately has fewer than the 20 labels required by
        # the V3.1 surrogate.  It still must validate real rollout, resume,
        # and selection paths; only learned pre-filtering is deferred.
        surrogate = None
        if len(all_labels) >= 20:
            _surrogate_checkpoint(all_labels, cycle_dir / "execution_surrogate.json")
            surrogate = fit_bundle(all_labels)
        _write_json(cycle_dir / "cycle_state.json", {
            "schema": "execution_v3_cycle_state_v1",
            "cycle_id": f"cycle_{iteration:03d}",
            "status": "completed",
            "label_count": len(all_labels),
            "agent_error_turns": 0,
        })
        _refresh_research_snapshot(args.output_dir)
        state["completed"].append({"iteration": iteration, "labels": len(all_labels), "max_score": max(float(row["final_score"]) for row in all_labels)})
        population = _next_population(
            population,
            all_labels,
            seed=92000 + iteration,
            # The first generation has too little design diversity for a safe
            # model-driven proposal pool.  Starting at cycle 2 gives at least
            # one full 5-panel, multi-seed real-label generation.
            surrogate=surrogate if iteration >= 1 else None,
        )
        state.update({"iteration": iteration + 1, "population": population, "status": "running"})
        _write_json(state_path, state)
        print(json.dumps(state["completed"][-1]), flush=True)
    state["status"] = "completed"
    _write_json(state_path, state)


if __name__ == "__main__":
    main()
