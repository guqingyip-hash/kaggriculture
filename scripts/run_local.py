"""Evaluate the local agent against the built-in random opponent."""

import argparse
import json
from pathlib import Path
from statistics import mean, median

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPLAY_DIR = PROJECT_ROOT / "replays"
AGENT_PATH = str(PROJECT_ROOT / "main.py")


def play(seed: int, seat: int, save_replay: bool = False) -> dict[str, object]:
    env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
    agents = [AGENT_PATH, "random"] if seat == 0 else ["random", AGENT_PATH]
    env.run(agents)
    final_step = env.steps[-1]
    own = final_step[seat]
    opponent = final_step[1 - seat]
    record: dict[str, object] = {
        "seed": seed,
        "seat": seat,
        "score": float(own.reward),
        "opponent_score": float(opponent.reward),
        "status": str(own.status),
    }
    if save_replay:
        REPLAY_DIR.mkdir(exist_ok=True)
        replay_path = REPLAY_DIR / f"baseline_seed_{seed}_seat_{seat}.json"
        replay_path.write_text(json.dumps(env.toJSON()), encoding="utf-8")
        record["replay"] = str(replay_path)
    return record


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=5, help="number of seeds")
    parser.add_argument("--start-seed", type=int, default=42)
    parser.add_argument("--save-replay", action="store_true")
    args = parser.parse_args()
    records = [
        play(seed, seat, args.save_replay)
        for seed in range(args.start_seed, args.start_seed + args.seeds)
        for seat in (0, 1)
    ]
    for record in records:
        print(record)
    scores = [float(record["score"]) for record in records]
    print({
        "games": len(records),
        "done": sum(record["status"] == "DONE" for record in records),
        "mean_score": round(mean(scores), 2),
        "median_score": round(median(scores), 2),
        "min_score": min(scores),
        "max_score": max(scores),
    })


if __name__ == "__main__":
    main()
