"""Resumable real-environment labels for parameterized livestock policies.

Episode rows are independent rollout labels. Daily rows are diagnostic/training
contexts and deliberately carry the same episode identifier so downstream
splits can prevent within-episode leakage.
"""

import argparse
import json
import sys
from dataclasses import fields
from pathlib import Path
from typing import Any

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.board import animal_positions, crop_positions
from farm_agent.controller import agent_with_policy
from farm_agent.livestock_search import LivestockGenome, genome_dict, livestock_policy
from farm_agent.memory import observe_opponent
from farm_agent.state import AgentState
from scripts.evaluate import RUNS_DIR, resolve_opponents


def _read_completed(path: Path) -> set[str]:
    if not path.exists():
        return set()
    completed: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            completed.add(str(json.loads(line)["episode_id"]))
        except (KeyError, TypeError, json.JSONDecodeError) as error:
            raise ValueError(f"invalid episode row {number} in {path}") from error
    return completed


def _genome(values: dict[str, Any]) -> LivestockGenome:
    expected = {field.name for field in fields(LivestockGenome)}
    if set(values) != expected:
        raise ValueError("population genome schema does not match LivestockGenome")
    return LivestockGenome(**{name: int(value) for name, value in values.items()})


def _daily_context(obs: dict[str, Any], genome: LivestockGenome) -> dict[str, Any]:
    state = AgentState.from_observation(obs)
    opponent = observe_opponent(obs)
    return {
        "day": state.day,
        "money": state.money,
        "hands": len(state.positions) - 1,
        "unlocked_quadrants": len(state.unlocked_quadrants),
        "wheat_plants": len(crop_positions(state.tiles, "WHEAT")),
        "melon_plants": len(crop_positions(state.tiles, "MELON")),
        "cows": len(animal_positions(state.tiles, "COW")),
        "sheep": len(animal_positions(state.tiles, "SHEEP")),
        "shed": {name: int(amount) for name, amount in state.shed.items()},
        "seeds": {name: int(amount) for name, amount in state.seeds.items()},
        "market_prices": {name: int(value) for name, value in state.market_prices.items()},
        "market_inventory": {name: int(value) for name, value in state.market_inventory.items()},
        "town_shops": list(state.unlocked_shops),
        "opponent_money": opponent.money,
        "opponent_hands": opponent.hands,
        "opponent_crops": opponent.crops,
        "opponent_animals": opponent.animals,
        "genome": genome_dict(genome),
    }


def _turn_errors(env: Any, seat: int) -> int:
    return sum(
        bool(log[seat].get("stderr", ""))
        for log in env.logs
        if isinstance(log, list) and len(log) > seat
    )


def run_episode(
    *, genome_id: int, genome: LivestockGenome, opponent_name: str,
    opponent: str, seed: int, seat: int, source_arm: str = "target_only",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    policy = livestock_policy(genome)
    daily: list[dict[str, Any]] = []

    def candidate(obs: dict[str, Any]) -> dict[str, list[Any]]:
        if int(obs.get("hour", 0)) == 0:
            daily.append(_daily_context(obs, genome))
        return agent_with_policy(obs, policy)

    env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
    env.run([candidate, opponent] if seat == 0 else [opponent, candidate])
    own = env.steps[-1][seat]
    rival = env.steps[-1][1 - seat]
    episode_id = f"g{genome_id}__{opponent_name}__s{seed}__seat{seat}"
    errors = _turn_errors(env, seat)
    label = {
        "episode_id": episode_id,
        "genome_id": genome_id,
        "genome": genome_dict(genome),
        "source_arm": source_arm,
        "opponent": opponent_name,
        "seed": seed,
        "seat": seat,
        "final_score": float(own.reward or 0.0),
        "opponent_score": float(rival.reward or 0.0),
        "score_difference": float(own.reward or 0.0) - float(rival.reward or 0.0),
        "outcome": "win" if (own.reward or 0.0) > (rival.reward or 0.0) else "loss" if (own.reward or 0.0) < (rival.reward or 0.0) else "tie",
        "agent_error_turns": errors,
    }
    for row in daily:
        row.update({
            "episode_id": episode_id,
            "genome_id": genome_id,
            "source_arm": source_arm,
            "opponent": opponent_name,
            "seed": seed,
            "seat": seat,
            "final_score": label["final_score"],
            "opponent_score": label["opponent_score"],
            "score_difference": label["score_difference"],
            "outcome": label["outcome"],
        })
    return label, daily


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("--opponents", nargs="+", required=True)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=33000)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    population = json.loads(args.population.read_text(encoding="utf-8"))["rows"]
    if args.limit is not None:
        population = population[:max(0, args.limit)]
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    episode_path = args.output_dir / "episodes.jsonl"
    daily_path = args.output_dir / "daily_rows.jsonl"
    completed = _read_completed(episode_path) if args.resume else set()
    total = len(population) * len(opponents) * args.seeds * 2
    print(f"planned_episodes={total} completed={len(completed)}")
    mode = "a" if args.resume else "w"
    with episode_path.open(mode, encoding="utf-8") as episodes, daily_path.open(mode, encoding="utf-8") as days:
        for row in population:
            genome_id = int(row["genome_id"])
            genome = _genome(row["genome"])
            source_arm = str(row.get("source_arm", "target_only"))
            for opponent_name, opponent in opponents:
                for seed in range(args.start_seed, args.start_seed + args.seeds):
                    for seat in (0, 1):
                        episode_id = f"g{genome_id}__{opponent_name}__s{seed}__seat{seat}"
                        if episode_id in completed:
                            continue
                        label, contexts = run_episode(
                            genome_id=genome_id, genome=genome,
                            opponent_name=opponent_name, opponent=opponent,
                            seed=seed, seat=seat, source_arm=source_arm,
                        )
                        episodes.write(json.dumps(label, sort_keys=True) + "\n")
                        episodes.flush()
                        for context in contexts:
                            days.write(json.dumps(context, sort_keys=True) + "\n")
                        days.flush()
                        print(json.dumps({
                            "episode_id": episode_id,
                            "score": label["final_score"],
                            "difference": label["score_difference"],
                            "daily_rows": len(contexts),
                        }))
    print(f"Episodes: {episode_path.resolve()}")
    print(f"Daily rows: {daily_path.resolve()}")


if __name__ == "__main__":
    main()
