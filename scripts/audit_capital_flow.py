"""Compare daily cash, capacity and stock trajectories of focal agents.

This is intentionally a measurement tool, not a new policy.  A negative cash
delta can be a sensible investment, so the output preserves seed/shed stock,
worker count, land, plants and animals beside every daily change.
"""

import argparse
import importlib.metadata
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.capital_ledger import DailyCapitalSnapshot, daily_peak_rows, snapshot
from farm_agent.optimization import optimization_agent
from scripts.evaluate import RUNS_DIR, resolve_opponents


def trace_capital_episode(env: Any, seat: int) -> dict[str, Any]:
    snapshots: list[DailyCapitalSnapshot] = []
    for step in env.steps:
        obs = step[seat].observation
        if not isinstance(obs, dict):
            continue
        row = snapshot(obs)
        snapshots.append(row)
    return {
        "final_score": float(env.steps[-1][seat].reward or 0.0),
        "days": daily_peak_rows(snapshots),
    }


def summarize(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_day: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for episode in episodes:
        for row in episode["days"]:
            by_day[int(row["day"])].append(row)
    result = []
    for day, rows in sorted(by_day.items()):
        cash_changes = [row["net_cash_change"] for row in rows if row["net_cash_change"] is not None]
        result.append({
            "day": day,
            "episodes": len(rows),
            "mean_money": round(mean(float(row["money"]) for row in rows), 2),
            "mean_net_cash_change": (round(mean(cash_changes), 2) if cash_changes else None),
            "mean_start_hands": round(mean(int(row["hands"]) for row in rows), 2),
            "mean_peak_hands": round(mean(int(row["peak_hands"]) for row in rows), 2),
            "mean_quadrants": round(mean(int(row["quadrants"]) for row in rows), 2),
            "mean_shed_units": round(mean(int(row["shed_units"]) for row in rows), 2),
        })
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", type=Path, help="Optional focal agent file; default is current optimizer.")
    parser.add_argument("--opponents", nargs="+", default=["frozen_notebook_v16_premium_market", "frozen_notebook_v17_market_storage"])
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=34000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    if args.agent is not None and not args.agent.is_file():
        parser.error(f"agent file does not exist: {args.agent}")
    focal = str(args.agent.resolve()) if args.agent else optimization_agent
    episodes = []
    for opponent_name, opponent in resolve_opponents(args.opponents, RUNS_DIR / "opponents"):
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
                env.run([focal, opponent] if seat == 0 else [opponent, focal])
                record = trace_capital_episode(env, seat)
                record.update({"opponent": opponent_name, "seed": seed, "seat": seat})
                episodes.append(record)
                print(f"capital opponent={opponent_name} seed={seed} seat={seat} final={record['final_score']:.0f}")
    report = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "environment_version": importlib.metadata.version("kaggle-environments"),
        "agent": str(args.agent.resolve()) if args.agent else "farm_agent.optimization.optimization_agent",
        "episodes": episodes,
        "daily_mean": summarize(episodes),
        "caveat": "net_cash_change is observational cash movement, not causal profit attribution",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Report saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
