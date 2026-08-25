"""Two-stage comparison of interacting crop and worker components."""

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.controller import agent_with_policy
from farm_agent.models import CropPlan, FarmPolicy
from scripts.evaluate import RUNS_DIR, resolve_opponents
from scripts.evolve_policy import robust_fitness


@dataclass(frozen=True)
class ComponentVariant:
    crop_template: str
    max_hands: int
    last_hiring_day: int
    minimum_cash: int = 500


CROP_TEMPLATES = {
    "ROBUST_6": (
        CropPlan("WHEAT", 4, 10, 4, 24),
        CropPlan("CARROT", 2, 20, 2, 25),
    ),
    "BALANCED_8": (
        CropPlan("WHEAT", 4, 10, 3, 26),
        CropPlan("CARROT", 4, 20, 3, 25),
    ),
    "FAST_8": (
        CropPlan("CARROT", 4, 20, 3, 26),
        CropPlan("WHEAT", 4, 10, 2, 24),
    ),
}


def build_variants() -> list[ComponentVariant]:
    variants: list[ComponentVariant] = []
    for template in CROP_TEMPLATES:
        variants.append(ComponentVariant(template, 0, 25))
        for hands in (1, 2, 3):
            for cutoff in (15, 20, 25):
                variants.append(ComponentVariant(template, hands, cutoff))
    return variants


def to_policy(variant: ComponentVariant) -> FarmPolicy:
    return FarmPolicy(
        CROP_TEMPLATES[variant.crop_template],
        max_hands_per_day=variant.max_hands,
        minimum_cash_after_hire=variant.minimum_cash,
        last_hiring_day=variant.last_hiring_day,
    )


def evaluate_policy(
    policy: FarmPolicy,
    opponent_specs: list[tuple[str, str]],
    seeds: list[int],
) -> dict[str, float | int]:
    def candidate(obs):
        return agent_with_policy(obs, policy)

    scores: list[float] = []
    differences: list[float] = []
    wins = 0
    for _, opponent_spec in opponent_specs:
        for seed in seeds:
            for seat in (0, 1):
                env = make(
                    "kaggriculture",
                    configuration={"episodeSteps": 720, "seed": seed},
                    debug=False,
                )
                agents = (
                    [candidate, opponent_spec]
                    if seat == 0
                    else [opponent_spec, candidate]
                )
                env.run(agents)
                errors = [
                    logs[seat].get("stderr", "")
                    for logs in env.logs
                    if isinstance(logs, list)
                    and len(logs) > seat
                    and logs[seat].get("stderr", "")
                ]
                if errors:
                    raise RuntimeError(
                        f"Component candidate failed on seed {seed}, seat {seat}:\n"
                        f"{errors[0]}"
                    )
                own = float(env.steps[-1][seat].reward or 0.0)
                rival = float(env.steps[-1][1 - seat].reward or 0.0)
                scores.append(own)
                differences.append(own - rival)
                wins += own > rival

    risk = robust_fitness(differences)
    return {
        **risk,
        "games": len(scores),
        "mean_score": round(mean(scores), 2),
        "win_rate": round(wins / len(scores), 4),
    }


def rank_variants(
    variants: list[ComponentVariant],
    evaluator,
) -> list[dict[str, object]]:
    results = [
        {
            "variant": asdict(variant),
            "result": evaluator(to_policy(variant)),
        }
        for variant in variants
    ]
    return sorted(
        results,
        key=lambda record: float(record["result"]["fitness"]),
        reverse=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--screen-seeds", type=int, default=1)
    parser.add_argument("--final-seeds", type=int, default=5)
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--screen-start", type=int, default=7000)
    parser.add_argument("--final-start", type=int, default=8000)
    args = parser.parse_args()
    if args.screen_seeds < 1 or args.final_seeds < 1 or args.top < 1:
        parser.error("seed counts and top must be positive")

    opponents = resolve_opponents(
        ["k002_champion", "k003_mixed", "k003_carrot"],
        RUNS_DIR / "opponents",
    )
    screening_seeds = list(
        range(args.screen_start, args.screen_start + args.screen_seeds)
    )
    final_seeds = list(
        range(args.final_start, args.final_start + args.final_seeds)
    )
    if set(screening_seeds) & set(final_seeds):
        parser.error("screening and final seeds must be disjoint")

    screening = rank_variants(
        build_variants(),
        lambda policy: evaluate_policy(policy, opponents, screening_seeds),
    )
    finalists = [
        ComponentVariant(**record["variant"])
        for record in screening[: min(args.top, len(screening))]
    ]
    final = rank_variants(
        finalists,
        lambda policy: evaluate_policy(policy, opponents, final_seeds),
    )
    report = {
        "metadata": {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "opponents": [name for name, _ in opponents],
            "screening_seeds": screening_seeds,
            "final_seeds": final_seeds,
            "total_variants": len(build_variants()),
            "finalists": len(finalists),
        },
        "screening": screening,
        "final": final,
    }
    RUNS_DIR.mkdir(exist_ok=True)
    output = RUNS_DIR / f"component_sweep_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()

