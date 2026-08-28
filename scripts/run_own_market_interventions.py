"""E4: causal A/B tests for one day's own crop-sale decision.

At each requested day the same recorded state is restored twice.  One branch
sells all currently shed inventory of a crop whenever it is available that
day; the other holds that crop for the day.  From the following day both
branches resume the ordinary optimization agent.  The paired terminal-score
difference is therefore evidence about this decision at this state, not a
cross-episode correlation.
"""

import argparse
import importlib.metadata
import json
import sys
from datetime import datetime
from pathlib import Path

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.counterfactual import (
    pure_steps,
    rollout_own_market_intervention,
    snapshot_memory,
)
from farm_agent.optimization import optimization_agent
from scripts.evaluate import MODERN_OPPONENTS, RUNS_DIR, resolve_opponents


def capture_episode(opponent, *, seed: int, seat: int, days: set[int]):
    """Play the incumbent once and retain restorable hour-zero snapshots."""
    decisions = {}

    def focal(obs):
        action = optimization_agent(obs)
        if int(obs.get("hour", 0)) == 0 and int(obs.get("day", 0)) in days:
            decisions[int(obs["day"])] = snapshot_memory(int(obs["player"]))
        return action

    env = make(
        "kaggriculture", configuration={"episodeSteps": 720, "seed": seed},
        debug=False,
    )
    env.run([focal, opponent] if seat == 0 else [opponent, focal])
    return env, decisions


def run_pair(
    opponent_name: str, opponent, *, seed: int, seat: int,
    day: int, crop: str, memory,
    env,
) -> dict:
    fork = day * 24
    common = {
        "steps": pure_steps(env, fork + 1),
        "seed": env.info["seed"],
        "configuration": dict(env.configuration),
        "opponent": opponent,
        "seat": seat,
        "player": seat,
        "memory_snapshot": memory,
        "crop": crop,
        "intervention_day": day,
    }
    sell = rollout_own_market_intervention(**common, mode="sell_all")
    hold = rollout_own_market_intervention(**common, mode="hold")
    return {
        "environment_version": importlib.metadata.version("kaggle-environments"),
        "opponent": opponent_name,
        "seed": seed,
        "seat": seat,
        "day": day,
        "crop": crop,
        "sell_all": sell,
        "hold": hold,
        "sell_all_minus_hold_score": round(
            sell["counterfactual_final_score"] - hold["counterfactual_final_score"], 2
        ),
        "sell_all_minus_hold_difference": round(
            sell["counterfactual_score_difference"]
            - hold["counterfactual_score_difference"], 2
        ),
        "crn_caveat": (
            "Divergent board occupancy can desynchronize later weed/shop draws; "
            "treat each paired delta as a noisy causal estimate."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--opponents", nargs="+", default=list(MODERN_OPPONENTS))
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=29000)
    parser.add_argument("--days", default="18,22,26")
    parser.add_argument("--crop", default="MELON")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    days = {int(value) for value in args.days.split(",")}
    if not days or min(days) < 0 or max(days) > 29:
        parser.error("--days must be comma-separated values from 0 through 29")
    if args.seeds < 1:
        parser.error("--seeds must be positive")

    rows = []
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    for opponent_name, opponent in opponents:
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                env, decisions = capture_episode(
                    opponent, seed=seed, seat=seat, days=days
                )
                for day, memory in decisions.items():
                    row = run_pair(
                        opponent_name, opponent, seed=seed, seat=seat,
                        day=day, crop=args.crop, memory=memory, env=env,
                    )
                    rows.append(row)
                    print(
                        f"opponent={opponent_name} seed={seed} seat={seat} "
                        f"day={day} sell-hold={row['sell_all_minus_hold_score']:.0f}"
                    )

    output = args.output or (
        RUNS_DIR / "datasets" / f"e4_own_market_{args.crop.lower()}_{args.start_seed}.jsonl"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )
    metadata = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "rows": len(rows), "crop": args.crop, "days": sorted(days),
        "opponents": args.opponents, "seeds": args.seeds,
        "start_seed": args.start_seed,
        "question": "Does selling all versus holding this crop today improve terminal reward?",
    }
    output.with_suffix(output.suffix + ".metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2))
    print(f"Dataset saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
