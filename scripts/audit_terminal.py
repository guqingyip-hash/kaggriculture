"""E2 terminal-loss audit: decompose where final score leaks.

Analysis-only post-processing of recorded episodes (env.steps). No policy
code is changed and the focal agent's actions are untouched.

Terminal decomposition at season end (all values in coins at final prices):

- unsold_shed_value: items left in the shed (capacity 100, seeds excluded);
- unsold_inventory_value: items still carried by units;
- unharvested_ready_value: field crops with yield_units > 0 never collected;
- growing_sunk_value: field crops with no yield yet (seed cost sunk);
- idle_tile_days: unlocked-but-empty tiles summed over days (capacity that
  was never planted; reported as tile-days, not coins);

In-season losses:

- drop_overflow_value: unit DROP deposits rejected by shed capacity;
- day_end_overflow_value: automatic day-end hand deposits rejected by shed
  capacity (bounded estimate; only computed on turns without SELL orders,
  where shed accounting is identifiable).
"""

import argparse
import importlib.metadata
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.optimization import optimization_agent
from farm_agent.validation import CROPS
from scripts.evaluate import MODERN_OPPONENTS, RUNS_DIR, resolve_opponents

SHED_CAPACITY = 100
SEED_PRICE = {"WHEAT": 10, "CARROT": 20, "TOMATO": 50, "STRAWBERRY": 100,
              "MELON": 80}


def _farms(obs):
    return obs.get("farms", [])


def _shed_sum(private):
    return sum((private.get("shed", {}) or {}).values())


def _inventory_sums(private):
    return [sum((inv or {}).values())
            for inv in (private.get("inventories", []) or [])]


def _value_items(items: dict, prices: dict[str, int]) -> float:
    return float(sum(
        count * prices.get(item, 0) for item, count in items.items()
    ))


def audit_episode(env, seat: int) -> dict:
    """Walk recorded steps and compute the loss decomposition."""
    steps = env.steps
    final_obs = steps[-1][seat].observation
    final_prices = {
        str(k): int(v)
        for k, v in (final_obs.get("market", {}) or {}).get(
            "prices", {}).items()
    }
    final_farm = _farms(final_obs)[seat]
    final_private = final_obs.get("private", {}) or {}

    drop_overflow_value = 0.0
    day_end_overflow_value = 0.0
    daily_money = {}
    idle_tile_days = 0

    for k in range(len(steps) - 1):
        before = steps[k][seat].observation
        after = steps[k + 1][seat].observation
        # The action returned for the observation at steps[k] is recorded on
        # steps[k + 1]: pair it with the transition it actually drove.
        action = steps[k + 1][seat].action or {}
        if not isinstance(action, dict):
            continue
        market_orders = action.get("market", []) or []
        has_sell = any(
            isinstance(order, list) and order and order[0] == "SELL"
            for order in market_orders
        )
        hour = int(before.get("hour", 0))
        day = int(before.get("day", 0))
        if hour == 0:
            farm = _farms(before)[seat]
            daily_money[day] = float(farm.get("money", 0.0))
            unlocked = set(farm.get("unlocked_quadrants", []))
            # quadrant side length 5 on a 10x10 board
            tiles = farm.get("tiles", [])
            for y, row in enumerate(tiles):
                for x, tile in enumerate(row):
                    quadrant = (
                        ("N" if y < 5 else "S") + ("W" if x < 5 else "E")
                    )
                    if tile is None and quadrant in unlocked:
                        idle_tile_days += 1

        if has_sell:
            continue  # shed accounting is not identifiable with SELL orders
        before_private = before.get("private", {}) or {}
        after_private = after.get("private", {}) or {}
        shed_gain = _shed_sum(after_private) - _shed_sum(before_private)
        prices_now = {
            str(key): int(value) for key, value in
            (before.get("market", {}) or {}).get("prices", {}).items()
        }
        unit_actions = [action.get("farmer", ["PASS"]),
                        *(action.get("hands", []) or [])]
        inv_before = _inventory_sums(before_private)
        inv_after = _inventory_sums(after_private)
        dropped_units = 0
        for index, unit_action in enumerate(unit_actions):
            if not (isinstance(unit_action, list) and unit_action):
                continue
            if str(unit_action[0]) != "DROP":
                continue
            dropped = max(0, (inv_before[index] if index < len(inv_before)
                              else 0)
                          - (inv_after[index] if index < len(inv_after)
                             else 0))
            dropped_units += dropped
        overflow = max(0, dropped_units - max(0, shed_gain))
        if overflow:
            # value at the cheapest carried product prices is unknowable per
            # unit; use mean market price as a bounded estimate
            mean_price = (
                sum(prices_now.values()) / len(prices_now)
                if prices_now else 0.0
            )
            drop_overflow_value += overflow * mean_price
        if hour == 23 and not dropped_units:
            hand_inv_before = sum(inv_before[1:])
            deposit_gain = max(0, shed_gain)
            lost = max(0, hand_inv_before - deposit_gain)
            if lost:
                mean_price = (
                    sum(prices_now.values()) / len(prices_now)
                    if prices_now else 0.0
                )
                day_end_overflow_value += lost * mean_price

    shed_value = _value_items(final_private.get("shed", {}) or {},
                              final_prices)
    inventory_value = 0.0
    for inv in final_private.get("inventories", []) or []:
        inventory_value += _value_items(inv or {}, final_prices)
    ready_value = 0.0
    sunk_value = 0.0
    for row in final_farm.get("tiles", []):
        for tile in row:
            if not (isinstance(tile, dict) and tile.get("kind") == "PLANT"):
                continue
            crop = str(tile.get("crop", ""))
            yield_units = int(tile.get("yield_units", 0) or 0)
            if yield_units > 0:
                ready_value += yield_units * final_prices.get(crop, 0)
            else:
                sunk_value += SEED_PRICE.get(crop, 0)

    final_score = float(steps[-1][seat].reward or 0.0)
    recoverable = shed_value + inventory_value + ready_value
    return {
        "daily_money": daily_money,
        "final_score": final_score,
        "terminal_unsold_shed_value": round(shed_value, 2),
        "terminal_unsold_inventory_value": round(inventory_value, 2),
        "terminal_unharvested_ready_value": round(ready_value, 2),
        "terminal_growing_sunk_value": round(sunk_value, 2),
        "idle_tile_days": idle_tile_days,
        "drop_overflow_value_estimate": round(drop_overflow_value, 2),
        "day_end_overflow_value_estimate": round(day_end_overflow_value, 2),
        "terminal_recoverable_value": round(recoverable, 2),
        "recoverable_share_of_final": round(
            recoverable / final_score, 4) if final_score else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--opponents", nargs="+",
        default=["modern_town_demand", "modern_global_v5"],
    )
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=27000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    episodes = []
    for opponent_name, opponent in opponents:
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                env = make(
                    "kaggriculture",
                    configuration={"episodeSteps": 720, "seed": seed},
                    debug=False,
                )
                agents = ([optimization_agent, opponent] if seat == 0
                          else [opponent, optimization_agent])
                env.run(agents)
                record = audit_episode(env, seat)
                record.update({
                    "environment_version": importlib.metadata.version(
                        "kaggle-environments"),
                    "seed": seed,
                    "seat": seat,
                    "opponent": opponent_name,
                })
                episodes.append(record)
                print(
                    f"audited opponent={opponent_name} seed={seed} "
                    f"seat={seat} final={record['final_score']:.0f} "
                    f"recoverable={record['terminal_recoverable_value']:.0f}"
                )

    aggregate = defaultdict(float)
    for record in episodes:
        for key, value in record.items():
            if isinstance(value, (int, float)) and key != "final_score":
                aggregate[key] += value
        aggregate["final_score"] += record["final_score"]
    n = max(1, len(episodes))
    aggregate = {key: round(value / n, 2) for key, value in
                 aggregate.items()}
    report = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "environment_version": importlib.metadata.version(
            "kaggle-environments"),
        "episodes": episodes,
        "aggregate_means": aggregate,
    }
    text = json.dumps(report, indent=2, sort_keys=True)
    print(json.dumps(aggregate, indent=2, sort_keys=True))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"Report saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
