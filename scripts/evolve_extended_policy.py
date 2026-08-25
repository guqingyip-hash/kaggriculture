"""Mixed-variable EA for crop, labour, market, fertilizer, and goose policy."""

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

from main import (AnimalPlan, CropPlan, FarmPolicy, FertilizerPlan,
                  SellingPlan, agent_with_policy)
from scripts.evaluate import RUNS_DIR, resolve_opponents
from scripts.evolve_policy import robust_fitness

PRIORITIES = ("WHEAT_FIRST", "CARROT_FIRST")


@dataclass(frozen=True)
class ExtendedGenome:
    # Crop component
    wheat_plots: int
    carrot_plots: int
    wheat_harvest_day: int
    carrot_harvest_day: int
    wheat_stop_day: int
    carrot_stop_day: int
    priority: str
    # Labour component
    max_hands: int
    minimum_cash: int
    hiring_stop_day: int
    # Dynamic selling component
    minimum_price_ratio: float
    liquidate_day: int
    shed_pressure_limit: int
    # Fertilizer component
    fertilizer_enabled: bool
    fertilizer_stock: int
    fertilizer_max_price: int
    # First animal-chain component
    goose_enabled: bool
    goose_count: int
    goose_purchase_stop_day: int
    goose_care: bool
    collect_fertilizer: bool


EXTENDED_BASELINE = ExtendedGenome(
    4, 4, 3, 3, 26, 25, "WHEAT_FIRST",
    3, 500, 25,
    0.0, 27, 80,
    False, 0, 100,
    False, 0, 18, True, True,
)

ECONOMIC_GOOSE_SEED = ExtendedGenome(
    4, 4, 3, 3, 26, 25, "WHEAT_FIRST",
    3, 500, 25,
    0.9, 27, 80,
    True, 1, 100,
    True, 1, 18, True, True,
)


def clamp(value: int | float, low: int | float, high: int | float):
    return max(low, min(high, value))


def repair(genome: ExtendedGenome) -> ExtendedGenome:
    wheat = int(clamp(genome.wheat_plots, 0, 8))
    carrot = int(clamp(genome.carrot_plots, 0, 8))
    if wheat + carrot < 2:
        wheat = 2 - carrot
    while wheat + carrot > 8:
        if wheat >= carrot and wheat > 0:
            wheat -= 1
        else:
            carrot -= 1

    wheat_harvest = int(clamp(genome.wheat_harvest_day, 2, 4))
    carrot_harvest = int(clamp(genome.carrot_harvest_day, 2, 3))
    fertilizer_enabled = bool(genome.fertilizer_enabled)
    goose_enabled = bool(genome.goose_enabled)
    return ExtendedGenome(
        wheat_plots=wheat,
        carrot_plots=carrot,
        wheat_harvest_day=wheat_harvest,
        carrot_harvest_day=carrot_harvest,
        wheat_stop_day=int(clamp(genome.wheat_stop_day, 18, 29 - wheat_harvest)),
        carrot_stop_day=int(clamp(genome.carrot_stop_day, 18, 29 - carrot_harvest)),
        priority=genome.priority if genome.priority in PRIORITIES else PRIORITIES[0],
        max_hands=int(clamp(genome.max_hands, 0, 4)),
        minimum_cash=int(clamp(genome.minimum_cash, 0, 1500)),
        hiring_stop_day=int(clamp(genome.hiring_stop_day, 10, 29)),
        minimum_price_ratio=round(float(clamp(genome.minimum_price_ratio, 0.0, 1.5)), 2),
        liquidate_day=int(clamp(genome.liquidate_day, 20, 29)),
        shed_pressure_limit=int(clamp(genome.shed_pressure_limit, 40, 100)),
        fertilizer_enabled=fertilizer_enabled,
        fertilizer_stock=(int(clamp(genome.fertilizer_stock, 1, 4))
                          if fertilizer_enabled else 0),
        fertilizer_max_price=int(clamp(genome.fertilizer_max_price, 50, 150)),
        goose_enabled=goose_enabled,
        goose_count=(int(clamp(genome.goose_count, 1, 3)) if goose_enabled else 0),
        goose_purchase_stop_day=int(clamp(genome.goose_purchase_stop_day, 5, 24)),
        goose_care=bool(genome.goose_care),
        collect_fertilizer=bool(genome.collect_fertilizer),
    )


def random_genome(rng: random.Random) -> ExtendedGenome:
    return repair(ExtendedGenome(
        rng.randint(0, 8), rng.randint(0, 8), rng.randint(2, 4),
        rng.randint(2, 3), rng.randint(18, 27), rng.randint(18, 27),
        rng.choice(PRIORITIES), rng.randint(0, 4),
        rng.randrange(0, 1501, 100), rng.randint(10, 29),
        round(rng.uniform(0.0, 1.5), 2), rng.randint(20, 29),
        rng.randint(40, 100), rng.choice((False, True)), rng.randint(1, 4),
        rng.randint(50, 150), rng.choice((False, True)), rng.randint(1, 3),
        rng.randint(5, 24), rng.choice((False, True)), rng.choice((False, True)),
    ))


def to_policy(genome: ExtendedGenome) -> FarmPolicy:
    genome = repair(genome)
    plans = {
        "WHEAT": CropPlan("WHEAT", genome.wheat_plots, 10,
                          genome.wheat_harvest_day, genome.wheat_stop_day),
        "CARROT": CropPlan("CARROT", genome.carrot_plots, 20,
                           genome.carrot_harvest_day, genome.carrot_stop_day),
    }
    order = (("WHEAT", "CARROT") if genome.priority == "WHEAT_FIRST"
             else ("CARROT", "WHEAT"))
    return FarmPolicy(
        crops=tuple(plans[crop] for crop in order if plans[crop].target_plots > 0),
        max_hands_per_day=genome.max_hands,
        minimum_cash_after_hire=genome.minimum_cash,
        last_hiring_day=genome.hiring_stop_day,
        selling=SellingPlan(
            minimum_price_ratio=genome.minimum_price_ratio,
            liquidate_from_day=genome.liquidate_day,
            shed_pressure_limit=genome.shed_pressure_limit,
        ),
        fertilizer=FertilizerPlan(
            enabled=genome.fertilizer_enabled,
            target_crops=("WHEAT", "CARROT"),
            max_stock=genome.fertilizer_stock,
            maximum_buy_price=genome.fertilizer_max_price,
        ),
        animal=AnimalPlan(
            target_count=genome.goose_count,
            last_purchase_day=genome.goose_purchase_stop_day,
            care=genome.goose_care,
            collect_fertilizer=genome.collect_fertilizer,
        ),
    )


def crossover(
    first: ExtendedGenome, second: ExtendedGenome, rng: random.Random
) -> ExtendedGenome:
    values = {field.name: rng.choice((getattr(first, field.name),
                                      getattr(second, field.name)))
              for field in fields(ExtendedGenome)}
    return repair(ExtendedGenome(**values))


def mutate(
    genome: ExtendedGenome, rng: random.Random, rate: float
) -> ExtendedGenome:
    values = asdict(genome)
    booleans = {"fertilizer_enabled", "goose_enabled", "goose_care",
                "collect_fertilizer"}
    for name in booleans:
        if rng.random() < rate:
            values[name] = not values[name]
    if rng.random() < rate:
        values["priority"] = (PRIORITIES[1] if genome.priority == PRIORITIES[0]
                              else PRIORITIES[0])
    if rng.random() < rate:
        values["minimum_price_ratio"] += rng.choice((-0.2, -0.1, 0.1, 0.2))
    for name in set(values) - booleans - {"priority", "minimum_price_ratio"}:
        if rng.random() < rate:
            step = 100 if name == "minimum_cash" else rng.choice((-2, -1, 1, 2))
            values[name] = int(values[name]) + step * rng.choice((-1, 1))
    return repair(ExtendedGenome(**values))


def evaluate_genome(genome, opponent_specs, seeds):
    policy = to_policy(genome)

    def candidate(obs):
        return agent_with_policy(obs, policy)

    scores: list[float] = []
    differences: list[float] = []
    for _, opponent in opponent_specs:
        for seed in seeds:
            for seat in (0, 1):
                env = make("kaggriculture",
                           configuration={"episodeSteps": 720, "seed": seed},
                           debug=False)
                agents = [candidate, opponent] if seat == 0 else [opponent, candidate]
                env.run(agents)
                errors = [
                    turn[seat].get("stderr", "")
                    for turn in env.logs
                    if isinstance(turn, list) and len(turn) > seat
                    and turn[seat].get("stderr", "")
                ]
                if errors:
                    raise RuntimeError(
                        f"Extended candidate failed on seed {seed}, "
                        f"seat {seat}:\n{errors[0]}"
                    )
                own = float(env.steps[-1][seat].reward or 0.0)
                rival = float(env.steps[-1][1 - seat].reward or 0.0)
                scores.append(own)
                differences.append(own - rival)
    return {**robust_fitness(differences), "games": len(scores),
            "mean_score": round(mean(scores), 2)}


def run_ga(*, population_size: int, generations: int, mutation_rate: float,
           rng: random.Random,
           evaluator: Callable[[ExtendedGenome], dict]):
    population = [EXTENDED_BASELINE, ECONOMIC_GOOSE_SEED]
    while len(population) < population_size:
        candidate = random_genome(rng)
        if candidate not in population:
            population.append(candidate)
    cache = {}

    def result(genome):
        if genome not in cache:
            cache[genome] = evaluator(genome)
        return cache[genome]

    history = []
    for generation in range(generations):
        ranked = sorted(population, key=lambda g: result(g)["fitness"], reverse=True)
        history.append({"generation": generation,
                        "best_genome": asdict(ranked[0]),
                        "best_result": result(ranked[0]),
                        "unique_evaluations": len(cache)})
        next_population = ranked[:1]
        while len(next_population) < population_size:
            pool = ranked[:max(2, len(ranked) // 2)]
            child = mutate(crossover(rng.choice(pool), rng.choice(pool), rng),
                           rng, mutation_rate)
            next_population.append(child)
        population = next_population
    ranked = sorted(population, key=lambda g: result(g)["fitness"], reverse=True)
    return ranked[0], result(ranked[0]), history


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--population", type=int, default=4)
    parser.add_argument("--generations", type=int, default=2)
    parser.add_argument("--mutation-rate", type=float, default=0.2)
    parser.add_argument("--train-seeds", type=int, default=1)
    parser.add_argument("--held-out-seeds", type=int, default=1)
    parser.add_argument("--ea-seed", type=int, default=7001)
    args = parser.parse_args()
    if args.population < 2 or args.generations < 1:
        parser.error("population must be >= 2 and generations must be >= 1")

    opponents = resolve_opponents(
        ["k002_champion", "k003_mixed", "k003_carrot"],
        RUNS_DIR / "opponents",
    )
    training_seeds = list(range(13000, 13000 + args.train_seeds))
    held_out_seeds = list(range(14000, 14000 + args.held_out_seeds))
    best, training_result, history = run_ga(
        population_size=args.population, generations=args.generations,
        mutation_rate=args.mutation_rate, rng=random.Random(args.ea_seed),
        evaluator=lambda genome: evaluate_genome(genome, opponents, training_seeds),
    )
    report = {
        "metadata": {"ea_seed": args.ea_seed,
                     "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                     "training_seeds": training_seeds,
                     "held_out_seeds": held_out_seeds,
                     "opponents": [name for name, _ in opponents],
                     "population_size": args.population,
                     "generations": args.generations,
                     "mutation_rate": args.mutation_rate},
        "best_genome": asdict(best),
        "training_result": training_result,
        "held_out_result": evaluate_genome(best, opponents, held_out_seeds),
        "baseline_held_out_result": evaluate_genome(
            EXTENDED_BASELINE, opponents, held_out_seeds),
        "history": history,
    }
    RUNS_DIR.mkdir(exist_ok=True)
    output = RUNS_DIR / f"extended_evolution_{datetime.now():%Y%m%d_%H%M%S}.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
