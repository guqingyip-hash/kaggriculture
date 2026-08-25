"""Small mixed-variable genetic search for Kaggriculture crop policies."""

import argparse
import json
import random
import sys
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Callable

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from main import CropPlan, FarmPolicy, agent_with_policy
from scripts.evaluate import RUNS_DIR, resolve_opponents

SEASON_LAST_DAY = 29
PRIORITIES = ("WHEAT_FIRST", "CARROT_FIRST")
P10_WEIGHT = 0.5
WORST_20_WEIGHT = 0.5


@dataclass(frozen=True)
class Genome:
    wheat_plots: int
    carrot_plots: int
    wheat_harvest_day: int
    carrot_harvest_day: int
    wheat_stop_day: int
    carrot_stop_day: int
    priority: str


BASELINE_GENOME = Genome(2, 2, 4, 3, 25, 26, "WHEAT_FIRST")


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


def repair(genome: Genome) -> Genome:
    wheat = clamp(genome.wheat_plots, 0, 8)
    carrot = clamp(genome.carrot_plots, 0, 8)
    if wheat + carrot < 2:
        wheat = 2 - carrot
    while wheat + carrot > 8:
        if wheat >= carrot and wheat > 0:
            wheat -= 1
        elif carrot > 0:
            carrot -= 1

    wheat_harvest = clamp(genome.wheat_harvest_day, 2, 4)
    carrot_harvest = clamp(genome.carrot_harvest_day, 2, 3)
    wheat_stop = clamp(genome.wheat_stop_day, 18, SEASON_LAST_DAY - wheat_harvest)
    carrot_stop = clamp(genome.carrot_stop_day, 18, SEASON_LAST_DAY - carrot_harvest)
    priority = genome.priority if genome.priority in PRIORITIES else PRIORITIES[0]
    return Genome(
        wheat, carrot, wheat_harvest, carrot_harvest,
        wheat_stop, carrot_stop, priority,
    )


def random_genome(rng: random.Random) -> Genome:
    return repair(Genome(
        wheat_plots=rng.randint(0, 8),
        carrot_plots=rng.randint(0, 8),
        wheat_harvest_day=rng.randint(2, 4),
        carrot_harvest_day=rng.randint(2, 3),
        wheat_stop_day=rng.randint(18, 27),
        carrot_stop_day=rng.randint(18, 27),
        priority=rng.choice(PRIORITIES),
    ))


def to_policy(genome: Genome) -> FarmPolicy:
    genome = repair(genome)
    plans = {
        "WHEAT": CropPlan(
            "WHEAT", genome.wheat_plots, 10,
            genome.wheat_harvest_day, genome.wheat_stop_day,
        ),
        "CARROT": CropPlan(
            "CARROT", genome.carrot_plots, 20,
            genome.carrot_harvest_day, genome.carrot_stop_day,
        ),
    }
    order = ("WHEAT", "CARROT") if genome.priority == "WHEAT_FIRST" else ("CARROT", "WHEAT")
    return FarmPolicy(tuple(plans[crop] for crop in order if plans[crop].target_plots > 0))


def percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = round((len(ordered) - 1) * quantile)
    return ordered[index]


def robust_fitness(differences: list[float]) -> dict[str, float]:
    """Score a policy while explicitly charging it for lower-tail losses."""
    if not differences:
        return {
            "fitness": 0.0,
            "mean_difference": 0.0,
            "p10_difference": 0.0,
            "worst_20pct_mean_difference": 0.0,
        }

    ordered = sorted(differences)
    tail_size = max(1, (len(ordered) + 4) // 5)
    mean_difference = mean(differences)
    p10_difference = percentile(differences, 0.1)
    worst_20pct_mean_difference = mean(ordered[:tail_size])
    fitness = (
        mean_difference
        + P10_WEIGHT * p10_difference
        + WORST_20_WEIGHT * worst_20pct_mean_difference
    )
    return {
        "fitness": round(fitness, 4),
        "mean_difference": round(mean_difference, 2),
        "p10_difference": round(p10_difference, 2),
        "worst_20pct_mean_difference": round(worst_20pct_mean_difference, 2),
    }


def evaluate_genome(
    genome: Genome,
    opponent_specs: list[tuple[str, str]],
    seeds: list[int],
) -> dict[str, float | int]:
    policy = to_policy(genome)

    def candidate_agent(obs):
        return agent_with_policy(obs, policy)

    scores: list[float] = []
    differences: list[float] = []
    wins = 0
    non_losses = 0
    for _, opponent_spec in opponent_specs:
        for seed in seeds:
            for seat in (0, 1):
                env = make(
                    "kaggriculture",
                    configuration={"episodeSteps": 720, "seed": seed},
                    debug=False,
                )
                agents = [candidate_agent, opponent_spec] if seat == 0 else [opponent_spec, candidate_agent]
                env.run(agents)
                error_logs = [
                    turn_logs[seat].get("stderr", "")
                    for turn_logs in env.logs
                    if isinstance(turn_logs, list)
                    and len(turn_logs) > seat
                    and turn_logs[seat].get("stderr", "")
                ]
                if error_logs:
                    raise RuntimeError(
                        f"Evolved candidate failed on seed {seed}, seat {seat}:\n"
                        f"{error_logs[0]}"
                    )
                own_score = float(env.steps[-1][seat].reward or 0.0)
                rival_score = float(env.steps[-1][1 - seat].reward or 0.0)
                difference = own_score - rival_score
                scores.append(own_score)
                differences.append(difference)
                wins += difference > 0
                non_losses += difference >= 0

    risk_metrics = robust_fitness(differences)
    return {
        **risk_metrics,
        "games": len(scores),
        "mean_score": round(mean(scores), 2),
        "win_rate": round(wins / len(scores), 4),
        "non_loss_rate": round(non_losses / len(scores), 4),
    }


def crossover(a: Genome, b: Genome, rng: random.Random) -> Genome:
    values = {
        field.name: rng.choice((getattr(a, field.name), getattr(b, field.name)))
        for field in fields(Genome)
    }
    return repair(Genome(**values))


def mutate(genome: Genome, rng: random.Random, rate: float) -> Genome:
    values = asdict(genome)
    integer_fields = [name for name in values if name != "priority"]
    for name in integer_fields:
        if rng.random() < rate:
            values[name] = int(values[name]) + rng.choice((-2, -1, 1, 2))
    if rng.random() < rate:
        values["priority"] = PRIORITIES[1] if genome.priority == PRIORITIES[0] else PRIORITIES[0]
    return repair(Genome(**values))


def tournament(
    population: list[Genome],
    fitness_of: Callable[[Genome], float],
    rng: random.Random,
    size: int = 3,
) -> Genome:
    contestants = rng.sample(population, min(size, len(population)))
    return max(contestants, key=fitness_of)


def run_ga(
    *,
    population_size: int,
    generations: int,
    mutation_rate: float,
    rng: random.Random,
    evaluator: Callable[[Genome], dict[str, float | int]],
) -> tuple[Genome, dict[str, float | int], list[dict[str, object]]]:
    population = [BASELINE_GENOME]
    while len(population) < population_size:
        candidate = random_genome(rng)
        if candidate not in population:
            population.append(candidate)

    cache: dict[Genome, dict[str, float | int]] = {}

    def result(genome: Genome) -> dict[str, float | int]:
        if genome not in cache:
            cache[genome] = evaluator(genome)
        return cache[genome]

    history: list[dict[str, object]] = []
    for generation in range(generations):
        ranked = sorted(population, key=lambda g: float(result(g)["fitness"]), reverse=True)
        best = ranked[0]
        history.append({
            "generation": generation,
            "best_genome": asdict(best),
            "best_result": result(best),
            "unique_evaluations": len(cache),
        })
        next_population = [best]
        while len(next_population) < population_size:
            parent_a = tournament(ranked, lambda g: float(result(g)["fitness"]), rng)
            parent_b = tournament(ranked, lambda g: float(result(g)["fitness"]), rng)
            child = mutate(crossover(parent_a, parent_b, rng), rng, mutation_rate)
            next_population.append(child)
        population = next_population

    ranked = sorted(population, key=lambda g: float(result(g)["fitness"]), reverse=True)
    best = ranked[0]
    return best, result(best), history


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--population", type=int, default=4)
    parser.add_argument("--generations", type=int, default=2)
    parser.add_argument("--mutation-rate", type=float, default=0.25)
    parser.add_argument("--train-seeds", type=int, default=1)
    parser.add_argument("--held-out-seeds", type=int, default=2)
    parser.add_argument("--ea-seed", type=int, default=2026)
    args = parser.parse_args()
    if args.population < 2 or args.generations < 1:
        parser.error("population must be >= 2 and generations must be >= 1")

    opponents = resolve_opponents(
        ["k002_champion", "k003_mixed", "k003_carrot"],
        RUNS_DIR / "opponents",
    )
    training_seeds = list(range(100, 100 + args.train_seeds))
    held_out_seeds = list(range(1000, 1000 + args.held_out_seeds))
    rng = random.Random(args.ea_seed)

    best, training_result, history = run_ga(
        population_size=args.population,
        generations=args.generations,
        mutation_rate=args.mutation_rate,
        rng=rng,
        evaluator=lambda genome: evaluate_genome(genome, opponents, training_seeds),
    )
    held_out_result = evaluate_genome(best, opponents, held_out_seeds)
    baseline_held_out = evaluate_genome(BASELINE_GENOME, opponents, held_out_seeds)
    report = {
        "metadata": {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "ea_seed": args.ea_seed,
            "training_seeds": training_seeds,
            "held_out_seeds": held_out_seeds,
            "opponents": [name for name, _ in opponents],
            "population_size": args.population,
            "generations": args.generations,
            "mutation_rate": args.mutation_rate,
            "fitness_formula": (
                "mean_difference + 0.5 * p10_difference + "
                "0.5 * worst_20pct_mean_difference"
            ),
        },
        "best_genome": asdict(best),
        "training_result": training_result,
        "held_out_result": held_out_result,
        "baseline_held_out_result": baseline_held_out,
        "history": history,
    }
    RUNS_DIR.mkdir(exist_ok=True)
    output = RUNS_DIR / f"evolution_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
