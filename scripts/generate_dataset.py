"""Generate JSONL trajectories for candidate-plan value learning."""

import argparse
import importlib.metadata
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.dataset import partition_axes, serialize_candidate
from farm_agent.optimization import optimization_decision
from farm_agent.telemetry import action_features, observation_features, town_signature
from scripts.evaluate import MODERN_OPPONENTS, RUNS_DIR, resolve_opponents


def run_episode(opponent_name: str, opponent: str, seed: int, seat: int):
    decisions = []

    def candidate(obs):
        action, selected, plans, _ = optimization_decision(obs)
        if int(obs.get("hour", 0)) == 0:
            decisions.append({
                "state": observation_features(obs),
                "candidates": [serialize_candidate(plan) for plan in plans],
                "selected_plan": selected.name,
                "action": action_features(action),
            })
        return action

    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 720, "seed": seed},
        debug=False,
    )
    env.run([candidate, opponent] if seat == 0 else [opponent, candidate])
    final = env.steps[-1]
    own_score = float(final[seat].reward or 0.0)
    opponent_score = float(final[1 - seat].reward or 0.0)
    final_obs = final[seat].observation
    signature = town_signature(final_obs)
    partitions = partition_axes(
        seed=seed, opponent=opponent_name, town_signature=signature
    )
    outcome = (
        "win" if own_score > opponent_score
        else "loss" if own_score < opponent_score
        else "tie"
    )
    for decision in decisions:
        decision.update({
            "environment_version": importlib.metadata.version(
                "kaggle-environments"
            ),
            "seed": seed,
            "seat": seat,
            "opponent": opponent_name,
            "final_town_signature": signature,
            "final_score": own_score,
            "opponent_score": opponent_score,
            "score_difference": own_score - opponent_score,
            "outcome": outcome,
            "return_from_state": (
                own_score - float(decision["state"]["own"]["money"])
            ),
            **partitions,
        })
    return decisions


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--opponents", nargs="+", default=list(MODERN_OPPONENTS)
    )
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=24200)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")

    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    rows = []
    for opponent_name, opponent in opponents:
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                episode_rows = run_episode(opponent_name, opponent, seed, seat)
                rows.extend(episode_rows)
                print(
                    f"completed opponent={opponent_name} seed={seed} "
                    f"seat={seat} rows={len(episode_rows)}"
                )

    output = args.output or (
        RUNS_DIR / "datasets"
        / f"candidate_plans_{args.start_seed}_{args.seeds}.jsonl"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    counts = Counter(row["strict_partition"] for row in rows)
    metadata = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "schema_version": 1,
        "environment_version": importlib.metadata.version("kaggle-environments"),
        "rows": len(rows),
        "episodes": len(opponents) * args.seeds * 2,
        "opponents": args.opponents,
        "start_seed": args.start_seed,
        "seed_count": args.seeds,
        "strict_partition_counts": dict(counts),
        "partition_policy": {
            "axes": ["seed", "opponent", "final_town_signature"],
            "strict": "test if any axis is test; validation if any remaining axis is validation",
        },
    }
    metadata_path = output.with_suffix(output.suffix + ".metadata.json")
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2))
    print(f"Dataset saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
