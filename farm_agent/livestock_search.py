"""Reproducible parameter space for the verified global-animal-task branch."""

from dataclasses import asdict, dataclass
import random

from .models import (
    DEADLINE_RESERVATION_EXECUTION,
    AnimalPlan,
    CropPlan,
    FarmPolicy,
    LandPlan,
    SellingPlan,
)


@dataclass(frozen=True)
class LivestockGenome:
    cows: int
    sheep: int
    animal_purchase_last_day: int
    max_hands: int
    operating_cash_reserve: int
    target_quadrants: int
    land_start_day: int
    wheat_plots: int
    melon_plots: int
    feed_reserve_days: int


def repair_livestock_genome(genome: LivestockGenome) -> LivestockGenome:
    """Clamp every gene to a legal, deliberately local search region."""
    quadrants = max(2, min(3, int(genome.target_quadrants)))
    capacity = quadrants * 25
    wheat = max(4, min(16, int(genome.wheat_plots)))
    melon = max(4, min(20, int(genome.melon_plots)))
    if wheat + melon > capacity:
        melon = capacity - wheat
    return LivestockGenome(
        cows=max(3, min(12, int(genome.cows))),
        sheep=max(3, min(12, int(genome.sheep))),
        animal_purchase_last_day=max(6, min(13, int(genome.animal_purchase_last_day))),
        max_hands=max(7, min(14, int(genome.max_hands))),
        operating_cash_reserve=max(400, min(3000, int(genome.operating_cash_reserve))),
        target_quadrants=quadrants,
        land_start_day=max(2, min(11, int(genome.land_start_day))),
        wheat_plots=wheat,
        melon_plots=melon,
        feed_reserve_days=max(2, min(5, int(genome.feed_reserve_days))),
    )


def random_livestock_genome(rng: random.Random) -> LivestockGenome:
    return repair_livestock_genome(LivestockGenome(
        cows=rng.randint(3, 12),
        sheep=rng.randint(3, 12),
        animal_purchase_last_day=rng.randint(6, 13),
        max_hands=rng.randint(7, 14),
        operating_cash_reserve=rng.randrange(400, 3001, 100),
        target_quadrants=rng.randint(2, 3),
        land_start_day=rng.randint(2, 11),
        wheat_plots=rng.randint(4, 16),
        melon_plots=rng.randint(4, 20),
        feed_reserve_days=rng.randint(2, 5),
    ))


def initial_livestock_population(size: int, *, seed: int) -> list[LivestockGenome]:
    if size < 1:
        raise ValueError("population size must be positive")
    rng = random.Random(seed)
    rows: list[LivestockGenome] = []
    while len(rows) < size:
        genome = random_livestock_genome(rng)
        if genome not in rows:
            rows.append(genome)
    return rows


def livestock_policy(genome: LivestockGenome) -> FarmPolicy:
    genome = repair_livestock_genome(genome)
    return FarmPolicy(
        crops=(
            CropPlan("WHEAT", genome.wheat_plots, 10, 4, 20),
            CropPlan("MELON", genome.melon_plots, 80, 12, 17),
        ),
        max_hands_per_day=genome.max_hands,
        minimum_cash_after_hire=genome.operating_cash_reserve,
        last_hiring_day=28,
        selling=SellingPlan(0.0, 27, 80, impact_sorted=True),
        animals=(
            AnimalPlan("COW", "PASTURE", genome.cows, genome.animal_purchase_last_day,
                       care=True, collect_fertilizer=True, buy_feed=True,
                       feed_reserve_days=genome.feed_reserve_days),
            AnimalPlan("SHEEP", "PASTURE", genome.sheep, genome.animal_purchase_last_day,
                       care=True, collect_fertilizer=True, buy_feed=True,
                       feed_reserve_days=genome.feed_reserve_days),
        ),
        land=LandPlan(
            genome.target_quadrants, genome.operating_cash_reserve,
            genome.land_start_day, 18, seed_budget_after_purchase=500,
        ),
        operating_cash_reserve=genome.operating_cash_reserve,
        global_task_scheduling=True,
        execution=DEADLINE_RESERVATION_EXECUTION,
    )


def genome_dict(genome: LivestockGenome) -> dict[str, int]:
    return asdict(repair_livestock_genome(genome))
