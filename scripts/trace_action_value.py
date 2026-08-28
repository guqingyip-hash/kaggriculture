"""E3 action-value attribution: classify every unit-hour of the promoted agent.

Analysis-only post-processing of recorded episodes (env.steps). The promoted
agent's actions are untouched. Each unit action is classified as:

- pass_avoidable / pass_unavoidable: PASS while visible work existed
  (unwatered plants, harvest-ready plants, or plantable capacity with seeds)
  versus PASS with nothing productive to do;
- move_confirmed / move_no_effect: movement that changed the unit position
  versus blocked or day-boundary movement;
- <op>_confirmed / <op>_no_effect: direct work (PLANT, WATER, HARVEST, ...)
  confirmed by a tile or inventory transition versus requests that changed
  nothing;
- market_confirmed / market_no_effect: market order batches confirmed by an
  aggregate money/shed/seeds/inventory fingerprint.

The summary includes a marginal-utilization curve: confirmed productive work
per unit-hour grouped by the number of hired hands that day.
"""

import argparse
import importlib.metadata
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.effect_audit import DIRECT_OPS, MOVE_OPS, PROFIT_RELEVANT_OPS
from farm_agent.pass_audit import assess_pass
from farm_agent.optimization import optimization_agent
from scripts.evaluate import RUNS_DIR, resolve_opponents

LAST_PLANTING_HEURISTIC_DAY = 25


def _farm(obs, seat):
    farms = obs.get("farms", [])
    return farms[seat] if len(farms) > seat else {}


def _positions(obs, seat):
    farm = _farm(obs, seat)
    raw = [farm.get("farmer", [-1, -1]), *(farm.get("hands", []) or [])]
    return [tuple(map(int, p)) for p in raw]


def _inventories(obs):
    private = obs.get("private", {}) or {}
    return [dict(inv or {})
            for inv in (private.get("inventories", []) or [])]


def _tile_at(obs, seat, position):
    tiles = _farm(obs, seat).get("tiles", [])
    x, y = position
    if 0 <= y < len(tiles) and 0 <= x < len(tiles[y]):
        return tiles[y][x]
    return None


def _work_available(obs, seat) -> bool:
    farm = _farm(obs, seat)
    unlocked = set(farm.get("unlocked_quadrants", []))
    empty_unlocked = False
    for y, row in enumerate(farm.get("tiles", [])):
        for x, tile in enumerate(row):
            if isinstance(tile, dict) and tile.get("kind") == "PLANT":
                if not tile.get("watered_today", True):
                    return True
                if int(tile.get("yield_units", 0) or 0) > 0:
                    return True
            elif tile is None:
                quadrant = ("N" if y < 5 else "S") + ("W" if x < 5 else "E")
                if quadrant in unlocked:
                    empty_unlocked = True
    private = obs.get("private", {}) or {}
    seeds = sum((private.get("seeds", {}) or {}).values())
    day = int(obs.get("day", 0))
    return (
        empty_unlocked and seeds > 0 and day <= LAST_PLANTING_HEURISTIC_DAY
    )


def _market_fingerprint(obs, seat):
    farm = _farm(obs, seat)
    private = obs.get("private", {}) or {}
    market = obs.get("market", {}) or {}
    return (
        float(farm.get("money", 0.0)),
        int(farm.get("hires_today", 0)),
        tuple(farm.get("unlocked_quadrants", [])),
        repr(private.get("shed", {})),
        repr(private.get("seeds", {})),
        repr(market.get("inventory", {})),
    )


def trace_episode(env, seat: int, keep_trace: bool = False) -> dict:
    steps = env.steps
    categories: Counter[str] = Counter()
    per_unit: dict[int, Counter[str]] = defaultdict(Counter)
    by_hands: dict[int, Counter[str]] = defaultdict(Counter)
    phase: dict[str, Counter[str]] = defaultdict(Counter)
    pass_details: Counter[str] = Counter()
    trace = []

    for k in range(len(steps) - 1):
        before = steps[k][seat].observation
        after = steps[k + 1][seat].observation
        # The action returned for the observation at steps[k] is recorded on
        # steps[k + 1]: pair it with the transition it actually drove.
        action = steps[k + 1][seat].action or {}
        if not isinstance(action, dict):
            continue
        day = int(before.get("day", 0))
        phase_name = (
            "early" if day < 10 else "mid" if day < 20 else "late"
        )
        hands_today = len(_farm(before, seat).get("hands", []) or [])
        work_available = _work_available(before, seat)
        before_pos = _positions(before, seat)
        after_pos = _positions(after, seat)
        before_inv = _inventories(before)
        after_inv = _inventories(after)
        same_day = day == int(after.get("day", 0))

        unit_actions = [action.get("farmer", ["PASS"]),
                        *(action.get("hands", []) or [])]
        for index, unit_action in enumerate(unit_actions):
            pass_detail = None
            operation = (
                str(unit_action[0])
                if isinstance(unit_action, list) and unit_action else "EMPTY"
            )
            if operation == "PASS" or operation == "EMPTY":
                category = (
                    "pass_avoidable" if work_available else "pass_unavoidable"
                )
                inventory = before_inv[index] if index < len(before_inv) else {}
                pass_detail = assess_pass(
                    before,
                    unit=index,
                    position=(before_pos[index] if index < len(before_pos) else (-1, -1)),
                    inventory=inventory,
                )
                pass_details[pass_detail.category] += 1
            elif operation in MOVE_OPS:
                moved = (
                    index < len(before_pos) and index < len(after_pos)
                    and same_day and before_pos[index] != after_pos[index]
                )
                category = "move_confirmed" if moved else "move_no_effect"
            elif operation in DIRECT_OPS:
                position = (before_pos[index] if index < len(before_pos)
                            else (-1, -1))
                tile_changed = _tile_at(before, seat, position) != _tile_at(
                    after, seat, position)
                inv_changed = (
                    (before_inv[index] if index < len(before_inv) else {})
                    != (after_inv[index] if index < len(after_inv) else {})
                )
                confirmed = tile_changed or inv_changed
                category = (
                    f"{operation.lower()}_confirmed" if confirmed
                    else f"{operation.lower()}_no_effect"
                )
            else:
                category = "other"
            categories[category] += 1
            per_unit[index][category] += 1
            by_hands[hands_today][category] += 1
            phase[phase_name][category] += 1
            if keep_trace:
                trace.append({
                    "step": k, "day": day, "hour": int(before.get("hour", 0)),
                    "unit": index, "op": operation, "category": category,
                    "pass_detail": pass_detail.category if pass_detail else None,
                })

        if action.get("market"):
            changed = _market_fingerprint(before, seat) != _market_fingerprint(
                after, seat)
            categories[
                "market_confirmed" if changed else "market_no_effect"] += 1

    def productive(counter: Counter) -> int:
        return sum(
            counter[f"{op.lower()}_confirmed"] for op in PROFIT_RELEVANT_OPS
        )

    def logistic(counter: Counter) -> int:
        return counter["pickup_confirmed"] + counter["drop_confirmed"]

    total_unit_hours = sum(
        count for category, count in categories.items()
        if not category.startswith("market_")
    )
    marginal_curve = {}
    for hands, counter in sorted(by_hands.items()):
        hours = sum(
            count for category, count in counter.items()
            if not category.startswith("market_")
        )
        marginal_curve[str(hands)] = {
            "unit_hours": hours,
            "productive_confirmed": productive(counter),
            "logistics_confirmed": logistic(counter),
            "move_confirmed": counter["move_confirmed"],
            "productive_per_unit_hour": (
                round(productive(counter) / hours, 4) if hours else 0.0
            ),
        }
    summary = {
        "final_score": float(steps[-1][seat].reward or 0.0),
        "total_unit_hours": total_unit_hours,
        "category_counts": dict(sorted(categories.items())),
        "productive_confirmed": productive(categories),
        "logistics_confirmed": logistic(categories),
        "productive_share": (
            round(productive(categories) / total_unit_hours, 4)
            if total_unit_hours else 0.0
        ),
        "pass_avoidable_share": (
            round(categories["pass_avoidable"] / total_unit_hours, 4)
            if total_unit_hours else 0.0
        ),
        "pass_detail_counts": dict(sorted(pass_details.items())),
        "per_unit": {
            str(index): dict(sorted(counter.items()))
            for index, counter in sorted(per_unit.items())
        },
        "by_phase": {
            name: dict(sorted(counter.items()))
            for name, counter in sorted(phase.items())
        },
        "marginal_utilization_by_hands": marginal_curve,
    }
    if keep_trace:
        summary["trace"] = trace
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--agent",
        type=Path,
        help=(
            "Optional focal agent file. When omitted, use the current "
            "optimization agent."
        ),
    )
    parser.add_argument(
        "--opponents", nargs="+",
        default=["modern_town_demand", "modern_global_v5"],
    )
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=27000)
    parser.add_argument("--keep-trace", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    if args.agent is not None and not args.agent.is_file():
        parser.error(f"agent file does not exist: {args.agent}")
    focal_agent = (
        str(args.agent.resolve()) if args.agent is not None
        else optimization_agent
    )

    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    episodes = []
    totals: Counter[str] = Counter()
    for opponent_name, opponent in opponents:
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                env = make(
                    "kaggriculture",
                    configuration={"episodeSteps": 720, "seed": seed},
                    debug=False,
                )
                agents = ([focal_agent, opponent] if seat == 0
                          else [opponent, focal_agent])
                env.run(agents)
                record = trace_episode(env, seat, keep_trace=args.keep_trace)
                record.update({
                    "environment_version": importlib.metadata.version(
                        "kaggle-environments"),
                    "seed": seed,
                    "seat": seat,
                    "opponent": opponent_name,
                })
                episodes.append(record)
                totals.update(record["category_counts"])
                print(
                    f"traced opponent={opponent_name} seed={seed} seat={seat} "
                    f"final={record['final_score']:.0f} "
                    f"productive_share={record['productive_share']:.3f} "
                    f"pass_avoidable={record['pass_avoidable_share']:.3f}"
                )

    report = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "agent": (
            str(args.agent.resolve()) if args.agent is not None
            else "farm_agent.optimization.optimization_agent"
        ),
        "environment_version": importlib.metadata.version(
            "kaggle-environments"),
        "episodes": episodes,
        "aggregate_category_counts": dict(sorted(totals.items())),
    }
    text = json.dumps(report, indent=2, sort_keys=True)
    print(json.dumps(report["aggregate_category_counts"], indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"Report saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
