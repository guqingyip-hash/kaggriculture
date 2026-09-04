"""Resumable four-island joint V4 EA with delayed surrogate assistance."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.execution_genome_v4 import (
    crossover_execution_genome_v4, execution_genome_v4_from_dict,
    mutate_execution_genome_v4, random_execution_genome_v4,
)
from farm_agent.macro_genome_v4 import (
    crossover_macro_genome_v4, macro_genome_v4_from_dict,
    mutate_macro_genome_v4, random_macro_genome_v4,
)
from farm_agent.surrogate_v4 import fit_bundle, predict
from scripts.generate_v4_population import build


def write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2), encoding="utf-8")
    tmp.replace(path)


def read_labels(paths: list[Path]) -> list[dict]:
    return [json.loads(line) for path in paths for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def scores(rows: list[dict], labels: list[dict]) -> dict[str, float]:
    grouped: dict[str, list[float]] = {}
    for label in labels:
        grouped.setdefault(str(label["candidate_id"]), []).append(float(label["final_score"]))
    return {
        str(row["candidate_id"]): statistics.mean(grouped.get(str(row["candidate_id"]), [-1e9]))
        - 0.25 * (statistics.pstdev(grouped[str(row["candidate_id"])]) if len(grouped.get(str(row["candidate_id"]), [])) > 1 else 0)
        for row in rows
    }


def child(first: dict, second: dict, rng: random.Random, generation: int, island: str) -> dict:
    macro = mutate_macro_genome_v4(crossover_macro_genome_v4(
        macro_genome_v4_from_dict(first["macro_genome"]), macro_genome_v4_from_dict(second["macro_genome"]), rng,
    ), rng, 0.15)
    execution = mutate_execution_genome_v4(crossover_execution_genome_v4(
        execution_genome_v4_from_dict(first["execution_genome"]), execution_genome_v4_from_dict(second["execution_genome"]), rng,
    ), rng, 0.18)
    return {"candidate_id": "pending", "generation": generation, "source_island": island,
            "mechanism_source": f"island_{island}_offspring", "macro_genome": asdict(macro), "execution_genome": asdict(execution)}


def next_population(rows: list[dict], labels: list[dict], generation: int, seed: int, bundle: dict | None) -> list[dict]:
    rng = random.Random(seed)
    fitness = scores(rows, labels)
    by_island = {name: [row for row in rows if row["source_island"] == name] for name in "ABCD"}
    result = []
    island_size = len(rows) // 4
    global_elites = sorted(rows, key=lambda row: fitness[str(row["candidate_id"])], reverse=True)[:8]
    for island in "ABCD":
        local = sorted(by_island[island] or global_elites, key=lambda row: fitness[str(row["candidate_id"])], reverse=True)
        elites = local[:max(2, island_size // 4)]
        candidates = [dict(row) for row in elites]
        proposals = []
        while len(proposals) < island_size * (3 if bundle else 1):
            if island == "D" and rng.random() < 0.55:
                proposal = {"candidate_id": "pending", "generation": generation, "source_island": island,
                            "mechanism_source": "island_D_random", "macro_genome": asdict(random_macro_genome_v4(rng)),
                            "execution_genome": asdict(random_execution_genome_v4(rng))}
            else:
                proposal = child(rng.choice(elites), rng.choice(global_elites if island == "C" else elites), rng, generation, island)
            proposals.append(proposal)
        if bundle:
            proposals.sort(key=lambda row: (
                predict(bundle, row["macro_genome"], row["execution_genome"])["score"]
                + 0.5 * predict(bundle, row["macro_genome"], row["execution_genome"])["uncertainty"]
            ), reverse=True)
        candidates.extend(proposals[:island_size - len(candidates)])
        result.extend(candidates[:island_size])
    if generation % 2 == 0:
        # Ring migration: replace each island's last two candidates with copies
        # of the previous island's top two, preserving provenance.
        for index, island in enumerate("ABCD"):
            source = "ABCD"[(index - 1) % 4]
            migrants = sorted(by_island[source] or global_elites, key=lambda row: fitness[str(row["candidate_id"])], reverse=True)[:2]
            start = index * island_size + island_size - 2
            for offset, migrant in enumerate(migrants):
                result[start + offset] = {**migrant, "generation": generation, "source_island": island,
                                          "mechanism_source": f"migrant_{source}_to_{island}"}
    for index, row in enumerate(result):
        row["candidate_id"] = f"g{generation:03d}_{index:04d}"
    return result


def call_collector(population: Path, labels: Path, seeds: int, start_seed: int, workers: int) -> None:
    subprocess.run([
        sys.executable, str(ROOT / "scripts" / "collect_v4_rollouts.py"), str(population),
        "--opponents", "pass", "--seeds", str(seeds), "--start-seed", str(start_seed),
        "--seats", "0", "--workers", str(workers), "--output", str(labels), "--resume",
    ], cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--generations", type=int, default=20)
    parser.add_argument("--population-size", type=int, default=64)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--v3-macro-panels", type=Path)
    parser.add_argument("--v3-execution", type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.population_size % 4:
        raise ValueError("population size must be divisible by four")
    root = args.output_dir
    state_path = root / "loop_state.json"
    if args.resume and state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        population = state["population"]
    else:
        population = build(args.population_size, 430000, args.v3_macro_panels, args.v3_execution)
        state = {"schema": "v4_four_island_loop_v1", "generation": 0, "status": "running", "completed": [], "population": population}
        write(state_path, state)
    while state["generation"] < args.generations:
        generation = int(state["generation"]); folder = root / f"generation_{generation:03d}"
        population_path = folder / "population.json"; labels_path = folder / "labels.jsonl"
        write(population_path, {"population_schema": "v4_joint_population_v1", "generation": generation, "rows": population})
        call_collector(population_path, labels_path, args.seeds, 440000 + generation * 100, args.workers)
        labels = read_labels([labels_path])
        expected = len(population) * args.seeds
        if len(labels) != expected or any(int(row["agent_error_turns"]) for row in labels):
            state.update({"status": "paused", "reason": "incomplete_or_error_labels"}); write(state_path, state)
            raise RuntimeError("V4 island search paused at rollout Gate")
        all_paths = sorted(root.glob("generation_*/labels.jsonl"))
        all_labels = read_labels(all_paths)
        bundle = fit_bundle(all_labels) if len(all_labels) >= 500 else None
        if bundle:
            write(folder / "surrogate.json", bundle)
        fitness = scores(population, labels)
        best = max(population, key=lambda row: fitness[str(row["candidate_id"])])
        result = {"generation": generation, "labels": len(labels), "best_candidate": best["candidate_id"],
                  "best_robust_fitness": fitness[str(best["candidate_id"])],
                  "maximum_episode_score": max(float(row["final_score"]) for row in labels),
                  "surrogate_active": bundle is not None}
        if result["best_robust_fitness"] >= 100_000:
            heldout_population = folder / "heldout_population.json"
            heldout_labels = folder / "heldout_40_labels.jsonl"
            write(heldout_population, {"population_schema": "v4_joint_population_v1", "generation": generation, "rows": [best]})
            call_collector(heldout_population, heldout_labels, 40, 490000, args.workers)
            heldout = read_labels([heldout_labels])
            if len(heldout) != 40 or any(int(row["agent_error_turns"]) for row in heldout):
                state.update({"status": "paused", "reason": "heldout_incomplete_or_error"}); write(state_path, state)
                raise RuntimeError("V4 held-out Gate is incomplete or contains Agent errors")
            heldout_scores = sorted(float(row["final_score"]) for row in heldout)
            heldout_report = {
                "labels": 40, "mean_score": statistics.mean(heldout_scores),
                "p10_score": heldout_scores[3], "maximum_score": heldout_scores[-1],
                "stable_120k": heldout_scores[3] >= 120_000,
            }
            write(folder / "heldout_40_report.json", heldout_report)
            result["heldout"] = heldout_report
        write(folder / "generation_report.json", result)
        state["completed"].append(result)
        population = next_population(population, labels, generation + 1, 450000 + generation, bundle)
        state.update({"generation": generation + 1, "population": population, "status": "running"})
        if result.get("heldout", {}).get("stable_120k"):
            state.update({"status": "stopped", "reason": "stable_120k_real_heldout", "incumbent": best})
        write(state_path, state)
        print(json.dumps(result), flush=True)
        if state["status"] == "stopped":
            return
    state["status"] = "completed"; write(state_path, state)


if __name__ == "__main__":
    main()
