"""EA search over a fully executable crop + livestock policy.

This is an experiment entry point.  It does not replace ``main.py``.
Every genome is converted to ``FarmPolicy`` and then evaluated through the
same task queue, controller, validator, and Kaggriculture environment used by
the real agent.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Callable

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.livestock_search import (  # noqa: E402
    LivestockGenome,
    initial_livestock_population,
    livestock_policy,
    random_livestock_genome,
    repair_livestock_genome,
)
from farm_agent.models import CropPlan, ECONOMIC_V5, FarmPolicy  # noqa: E402
from farm_agent.controller import agent_with_policy  # noqa: E402
from scripts.evaluate import MODERN_OPPONENTS, RUNS_DIR, resolve_opponents  # noqa: E402


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[round((len(ordered) - 1) * q)]


def robust_metrics(differences: list[float]) -> dict[str, float]:
    """Rank policies by winning margin while charging lower-tail losses."""
    if not differences:
        return {"fitness": 0.0, "mean_margin": 0.0,
                "p10_margin": 0.0, "worst_20pct_mean": 0.0}
    ordered = sorted(differences)
    tail = max(1, (len(ordered) + 4) // 5)
    avg = mean(differences)
    p10 = percentile(differences, 0.10)
    worst = mean(ordered[:tail])
    return {
        "fitness": round(avg + 0.5 * p10 + 0.5 * worst, 4),
        "mean_margin": round(avg, 2),
        "p10_margin": round(p10, 2),
        "worst_20pct_mean": round(worst, 2),
    }


def play_policy(
    policy: FarmPolicy,
    opponents: list[tuple[str, str]],
    seeds: list[int],
) -> dict[str, float | int]:
    """Evaluate one executable policy in both seats against every opponent."""
    scores: list[float] = []
    margins: list[float] = []
    wins = 0
    errors = 0

    def candidate(obs):
        return agent_with_policy(obs, policy)

    for _, opponent_spec in opponents:
        for seed in seeds:
            for seat in (0, 1):
                env = make(
                    "kaggriculture",
                    configuration={"episodeSteps": 720, "seed": seed},
                    debug=False,
                )
                agents = [candidate, opponent_spec] if seat == 0 else [opponent_spec, candidate]
                env.run(agents)
                for turn_logs in env.logs:
                    if isinstance(turn_logs, list) and len(turn_logs) > seat:
                        errors += bool(turn_logs[seat].get("stderr", ""))
                own = float(env.steps[-1][seat].reward or 0.0)
                rival = float(env.steps[-1][1 - seat].reward or 0.0)
                scores.append(own)
                margins.append(own - rival)
                wins += own > rival

    result: dict[str, float | int] = {
        **robust_metrics(margins),
        "games": len(scores),
        "mean_score": round(mean(scores), 2) if scores else 0.0,
        "win_rate": round(wins / len(scores), 4) if scores else 0.0,
        "agent_error_turns": errors,
    }
    return result


def crossover(a: LivestockGenome, b: LivestockGenome, rng: random.Random) -> LivestockGenome:
    values = {
        name: rng.choice((getattr(a, name), getattr(b, name)))
        for name in asdict(a)
    }
    return repair_livestock_genome(LivestockGenome(**values))


def mutate(genome: LivestockGenome, rng: random.Random, rate: float) -> LivestockGenome:
    values = asdict(genome)
    steps = {
        "cows": 1, "sheep": 1, "animal_purchase_last_day": 1,
        "max_hands": 1, "operating_cash_reserve": 100,
        "target_quadrants": 1, "land_start_day": 1,
        "wheat_plots": 2, "melon_plots": 2, "feed_reserve_days": 1,
    }
    for name, step in steps.items():
        if rng.random() < rate:
            values[name] += rng.choice((-step, step))
    return repair_livestock_genome(LivestockGenome(**values))


def run_ga(
    *,
    population_size: int,
    generations: int,
    mutation_rate: float,
    rng: random.Random,
    evaluator: Callable[[LivestockGenome], dict[str, float | int]],
) -> tuple[LivestockGenome, dict[str, float | int], list[dict[str, object]]]:
    population = initial_livestock_population(population_size, seed=rng.randrange(1_000_000))
    cache: dict[LivestockGenome, dict[str, float | int]] = {}

    def result(genome: LivestockGenome) -> dict[str, float | int]:
        if genome not in cache:
            cache[genome] = evaluator(genome)
        return cache[genome]

    history: list[dict[str, object]] = []
    for generation in range(generations):
        ranked = sorted(population, key=lambda item: float(result(item)["fitness"]), reverse=True)
        best = ranked[0]
        history.append({
            "generation": generation,
            "best_genome": asdict(best),
            "best_result": result(best),
            "unique_evaluations": len(cache),
        })
        next_population = [best]
        while len(next_population) < population_size:
            parent_a = rng.choice(ranked[:max(2, population_size // 2)])
            parent_b = rng.choice(ranked[:max(2, population_size // 2)])
            next_population.append(mutate(crossover(parent_a, parent_b, rng), rng, mutation_rate))
        population = next_population

    ranked = sorted(population, key=lambda item: float(result(item)["fitness"]), reverse=True)
    return ranked[0], result(ranked[0]), history


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--population", type=int, default=4)
    parser.add_argument("--generations", type=int, default=1)
    parser.add_argument("--train-seeds", type=int, default=1)
    parser.add_argument("--held-out-seeds", type=int, default=1)
    parser.add_argument("--opponents", nargs="+", default=["modern_global_v5", "modern_town_demand"])
    parser.add_argument("--ea-seed", type=int, default=2026)
    parser.add_argument("--mutation-rate", type=float, default=0.25)
    args = parser.parse_args()
    if args.population < 2 or args.generations < 1:
        parser.error("population must be >= 2 and generations must be >= 1")

    opponent_names = [name for name in args.opponents if name in MODERN_OPPONENTS]
    if not opponent_names:
        parser.error("at least one opponent must be in the modern frozen pool")
    opponents = resolve_opponents(opponent_names, RUNS_DIR / "opponents")
    train_seeds = list(range(36000, 36000 + args.train_seeds))
    held_out_seeds = list(range(36100, 36100 + args.held_out_seeds))

    def evaluate(genome: LivestockGenome, seeds: list[int]) -> dict[str, float | int]:
        return play_policy(livestock_policy(genome), opponents, seeds)

    rng = random.Random(args.ea_seed)
    best, train_result, history = run_ga(
        population_size=args.population,
        generations=args.generations,
        mutation_rate=args.mutation_rate,
        rng=rng,
        evaluator=lambda genome: evaluate(genome, train_seeds),
    )
    best_held_out = evaluate(best, held_out_seeds)
    baseline_results = {
        "economic_v5": play_policy(ECONOMIC_V5, opponents, held_out_seeds),
        "livestock_default": play_policy(
            livestock_policy(LivestockGenome(8, 6, 11, 12, 800, 3, 2, 8, 12, 3)),
            opponents, held_out_seeds,
        ),
    }
    report = {
        "metadata": {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "opponents": opponent_names,
            "train_seeds": train_seeds,
            "held_out_seeds": held_out_seeds,
            "population_size": args.population,
            "generations": args.generations,
            "mutation_rate": args.mutation_rate,
            "fitness": "mean_margin + 0.5*p10_margin + 0.5*worst_20pct_mean",
        },
        "best_genome": asdict(best),
        "best_policy": asdict(livestock_policy(best)),
        "training_result": train_result,
        "held_out_result": best_held_out,
        "baselines_held_out": baseline_results,
        "history": history,
    }
    output_dir = RUNS_DIR / "livestock_evolution"
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"evolution_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
