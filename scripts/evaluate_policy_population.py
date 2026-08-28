"""Create real rollout labels for top constrained EA genomes.

This is deliberately separate from population generation.  Use the cheap
mechanistic proxy only to select a small Top-K; this script supplies the costly
environment labels that a fitted surrogate is allowed to learn from.
"""

import argparse
import json
import sys
from dataclasses import fields
from pathlib import Path
from statistics import mean

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.controller import agent_with_policy
from farm_agent.policy_search import PolicyGenome, to_policy
from scripts.evaluate import MODERN_OPPONENTS, RUNS_DIR, resolve_opponents
from scripts.evolve_policy import robust_fitness


def genome_from_dict(values: dict) -> PolicyGenome:
    expected = {field.name for field in fields(PolicyGenome)}
    if set(values) != expected:
        raise ValueError("population genome schema does not match PolicyGenome")
    return PolicyGenome(**values)


def select_population_rows(
    population: list[dict], *, top_k: int | None, ranks: str | None
) -> list[dict]:
    """Select either a proxy Top-K or an explicit stratified rank sample."""
    if ranks is not None:
        if top_k is not None:
            raise ValueError("use either top_k or explicit ranks, not both")
        requested = [int(value) for value in ranks.split(",") if value.strip()]
        by_rank = {int(row["rank"]): row for row in population}
        missing = [rank for rank in requested if rank not in by_rank]
        if missing:
            raise ValueError(f"requested ranks are unavailable: {missing}")
        if len(set(requested)) != len(requested):
            raise ValueError("requested ranks must be unique")
        return [by_rank[rank] for rank in requested]
    if top_k is None or top_k < 1:
        raise ValueError("top_k must be positive when ranks is omitted")
    return population[:top_k]


def evaluate_genome(genome: PolicyGenome, opponents, seeds: list[int]) -> dict:
    policy = to_policy(genome)

    def candidate(obs):
        return agent_with_policy(obs, policy)

    scores, differences = [], []
    errors = 0
    for opponent_name, opponent in opponents:
        for seed in seeds:
            for seat in (0, 1):
                env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed},
                           debug=False)
                env.run([candidate, opponent] if seat == 0 else [opponent, candidate])
                own = env.steps[-1][seat]
                rival = env.steps[-1][1 - seat]
                turn_errors = sum(
                    bool(log[seat].get("stderr", ""))
                    for log in env.logs if isinstance(log, list) and len(log) > seat
                )
                errors += turn_errors
                if turn_errors:
                    raise RuntimeError(
                        f"genome failed against {opponent_name}, seed={seed}, seat={seat}"
                    )
                score = float(own.reward or 0.0)
                scores.append(score)
                differences.append(score - float(rival.reward or 0.0))
    risk = robust_fitness(differences)
    # The target is deliberately robust rather than raw reward-only.
    return {
        "realized_fitness": float(risk["fitness"]),
        "mean_score": round(mean(scores), 2),
        "mean_score_difference": risk["mean_difference"],
        "p10_score_difference": risk["p10_difference"],
        "worst_20pct_mean_difference": risk["worst_20pct_mean_difference"],
        "games": len(scores), "agent_error_turns": errors,
    }


def completed_ranks(output: Path) -> set[int]:
    """Return safely parsed ranks from an interrupted JSONL label run."""
    if not output.exists():
        return set()
    ranks: set[int] = set()
    for line_number, line in enumerate(output.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            rank = int(row["rank_by_proxy"])
        except (TypeError, ValueError, json.JSONDecodeError, KeyError) as exc:
            raise ValueError(
                f"cannot resume: invalid JSONL row {line_number} in {output}"
            ) from exc
        if rank in ranks:
            raise ValueError(f"cannot resume: duplicate rank {rank} in {output}")
        ranks.add(rank)
    return ranks


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--top-k", type=int, default=20)
    group.add_argument(
        "--ranks",
        help="comma-separated proxy ranks for a stratified calibration sample",
    )
    parser.add_argument("--opponents", nargs="+", default=list(MODERN_OPPONENTS))
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=30000)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="append only missing ranks to an existing JSONL output after interruption",
    )
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    population = json.loads(args.population.read_text(encoding="utf-8"))["rows"]
    try:
        selected = select_population_rows(
            population,
            top_k=args.top_k if args.ranks is None else None,
            ranks=args.ranks,
        )
    except ValueError as exc:
        parser.error(str(exc))
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    seeds = list(range(args.start_seed, args.start_seed + args.seeds))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    done = completed_ranks(args.output) if args.resume else set()
    selected = [row for row in selected if int(row["rank"]) not in done]
    mode = "a" if args.resume else "w"
    if not selected:
        print("No missing ranks to evaluate.")
        return
    for candidate in selected:
        genome = genome_from_dict(candidate["genome"])
        result = evaluate_genome(genome, opponents, seeds)
        row = {"rank_by_proxy": candidate["rank"],
               "proxy_fitness": candidate["proxy_fitness"],
               "genome": candidate["genome"], **result}
        with args.output.open(mode, encoding="utf-8") as stream:
            stream.write(json.dumps(row, sort_keys=True) + "\n")
            stream.flush()
        mode = "a"
        print(json.dumps({"rank": candidate["rank"], **result}))
    print(f"Rollout labels saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
