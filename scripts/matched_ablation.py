"""Shared matched opponent/seed/seat runner for experimental agent variants."""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate import resolve_opponents, summarize


def _count_tiles(tiles) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in tiles:
        for tile in row:
            if not isinstance(tile, dict):
                continue
            if tile.get("animal"):
                key = f"animal_{tile['animal']}"
            elif tile.get("kind") == "PLANT":
                key = f"crop_{tile.get('crop', '?')}"
            else:
                continue
            counts[key] = counts.get(key, 0) + 1
    return counts


def episode_features(env, seat: int, feature_step: int = 0) -> dict:
    """Return only information observable at one declared decision point.

    This function is called after an episode for convenience, but it must not
    turn terminal state into a selector input.  ``feature_step=0`` is the
    correct default for choosing an opening arm.  A later feature step is
    valid only for a policy that makes a *new* decision at that same step.
    """
    steps = env.steps
    step = min(max(0, int(feature_step)), len(steps) - 1)
    observation = steps[step][seat].observation
    rival = 1 - seat
    own_farm = observation["farms"][seat]
    rival_farm = observation["farms"][rival]
    prices = (observation.get("market", {}) or {}).get("prices", {}) or {}
    return {
        "feature_step": step,
        "town_shops": sorted(
            (observation.get("town", {}) or {}).get("unlocked_shops", [])
        ),
        "market_prices": {
            p: int(prices[p]) for p in
            ("WHEAT", "STRAWBERRY", "MILK", "WOOL", "FERTILIZER", "MELON")
            if p in prices
        },
        "own_money": float(own_farm.get("money", 0.0)),
        "own_hands": len(own_farm.get("hands", []) or []),
        "own_quadrants": len(own_farm.get("unlocked_quadrants", []) or []),
        "own_tiles": _count_tiles(own_farm.get("tiles", [])),
        "opponent_money": float(rival_farm.get("money", 0.0)),
        "opponent_hands": len(rival_farm.get("hands", []) or []),
        "opponent_tiles": _count_tiles(rival_farm.get("tiles", [])),
    }


def run_variant(
    name: str,
    agent_path: Path,
    opponents: list[tuple[str, str]],
    seeds: list[int],
    collect_features: bool = False,
    feature_step: int = 0,
) -> list[dict]:
    """Run one variant against every matched opponent/seed/seat condition."""
    records = []
    for opponent_name, opponent in opponents:
        for seed in seeds:
            for seat in (0, 1):
                started = time.perf_counter()
                env = make(
                    "kaggriculture",
                    configuration={"episodeSteps": 720, "seed": seed},
                    debug=False,
                )
                agents = (
                    [str(agent_path), opponent]
                    if seat == 0
                    else [opponent, str(agent_path)]
                )
                env.run(agents)
                final = env.steps[-1][seat]
                other = env.steps[-1][1 - seat]
                score = float(final.reward or 0.0)
                opponent_score = float(other.reward or 0.0)
                difference = score - opponent_score
                records.append({
                    "variant": name,
                    "opponent": opponent_name,
                    "seed": seed,
                    "seat": seat,
                    "score": score,
                    "opponent_score": opponent_score,
                    "score_difference": difference,
                    "outcome": (
                        "win" if difference > 0
                        else "tie" if difference == 0
                        else "loss"
                    ),
                    "status": final.status,
                    "elapsed_seconds": round(time.perf_counter() - started, 6),
                    "agent_error_turns": sum(
                        1 for step in env.steps if step[seat].status == "ERROR"
                    ),
                })
                if collect_features:
                    records[-1]["features"] = episode_features(
                        env, seat, feature_step,
                    )
    return records


def build_report(
    *,
    variants: dict[str, Path],
    opponent_names: list[str],
    opponents: list[tuple[str, str]],
    seeds: list[int],
    collect_features: bool = False,
    feature_step: int = 0,
) -> dict:
    """Build one immutable report without relying on mutable module globals."""
    records = []
    for name, path in variants.items():
        records.extend(
            run_variant(
                name, path, opponents, seeds, collect_features, feature_step,
            )
        )
    return {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "variants": list(variants),
        "opponents": opponent_names,
        "seeds": seeds,
        "records": records,
        "summary": {
            name: summarize([row for row in records if row["variant"] == name])
            for name in variants
        },
    }


def run_cli(variants: dict[str, Path], *, description: str) -> None:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--opponents",
        nargs="+",
        default=[
            "frozen_notebook_v16_premium_market",
            "frozen_notebook_v17_market_storage",
        ],
    )
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--start-seed", type=int, default=33200)
    parser.add_argument(
        "--features", action="store_true",
        help="Attach decision-time context features to each record.",
    )
    parser.add_argument(
        "--feature-step", type=int, default=0,
        help=(
            "Observation step used for feature logging. Default 0 is the "
            "only valid setting for an opening-arm selector."
        ),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    opponents = resolve_opponents(
        args.opponents, PROJECT_ROOT / "runs" / "opponents"
    )
    seed_values = list(range(args.start_seed, args.start_seed + args.seeds))
    report = build_report(
        variants=variants,
        opponent_names=args.opponents,
        opponents=opponents,
        seeds=seed_values,
        collect_features=args.features,
        feature_step=args.feature_step,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    print(f"Report saved to: {args.output.resolve()}")
