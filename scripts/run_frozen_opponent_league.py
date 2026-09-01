"""Run a resumable, seat-balanced league among frozen Kaggriculture agents."""

from __future__ import annotations

import argparse
import concurrent.futures
import itertools
import json
from collections import defaultdict
from pathlib import Path
import sys
from typing import Any

from kaggle_environments import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.evaluate import RUNS_DIR, resolve_opponents


DEFAULT_AGENTS = (
    "k004_robust", "k005_fast", "k005_balanced", "k006_economic",
    "frozen_notebook_v16_premium_market", "frozen_notebook_v17_market_storage",
    "frozen_notebook_v20_adaptive_multiroute", "frozen_notebook_v21_route_portfolio",
)


def _episode_id(first: str, second: str, seed: int, first_seat: int) -> str:
    return f"league__{first}__vs__{second}__s{seed}__{first}_seat{first_seat}"


def _play(job: dict[str, Any]) -> dict[str, Any]:
    first_seat = int(job["first_seat"])
    specs = [job["first_spec"], job["second_spec"]] if first_seat == 0 else [job["second_spec"], job["first_spec"]]
    env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": int(job["seed"])}, debug=False)
    env.run(specs)
    final = env.steps[-1]
    first_state, second_state = final[first_seat], final[1 - first_seat]
    seat_errors = [sum(bool(log[seat].get("stderr", "")) for log in env.logs if isinstance(log, list) and len(log) > seat) for seat in (0, 1)]
    first_score, second_score = float(first_state.reward or 0.0), float(second_state.reward or 0.0)
    winner = job["first"] if first_score > second_score else job["second"] if second_score > first_score else "tie"
    return {"schema": "frozen_opponent_league_game_v1", **job, "first_score": first_score, "second_score": second_score, "first_error_turns": seat_errors[first_seat], "second_error_turns": seat_errors[1 - first_seat], "winner": winner}


def _summary(rows: list[dict[str, Any]], agents: list[str]) -> dict[str, Any]:
    table = {name: {"games": 0, "wins": 0, "ties": 0, "losses": 0, "score_difference_sum": 0.0, "errors": 0} for name in agents}
    pairwise: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        first, second = row["first"], row["second"]
        delta = float(row["first_score"]) - float(row["second_score"])
        for name, value, error_key in ((first, delta, "first_error_turns"), (second, -delta, "second_error_turns")):
            entry = table[name]
            entry["games"] += 1; entry["score_difference_sum"] += value; entry["errors"] += int(row[error_key])
            if row["winner"] == name: entry["wins"] += 1
            elif row["winner"] == "tie": entry["ties"] += 1
            else: entry["losses"] += 1
        pairwise["|".join(sorted((first, second)))].append(row)
    ranking = []
    for name, value in table.items():
        games = max(1, value["games"])
        ranking.append({"agent": name, **value, "win_rate": (value["wins"] + 0.5 * value["ties"]) / games, "mean_score_difference": value["score_difference_sum"] / games})
    ranking.sort(key=lambda row: (row["win_rate"], row["mean_score_difference"]), reverse=True)
    pair_summary = []
    for key, games in sorted(pairwise.items()):
        first = key.split("|")[0]
        deltas = [float(row["first_score"]) - float(row["second_score"]) if row["first"] == first else float(row["second_score"]) - float(row["first_score"]) for row in games]
        pair_summary.append({"pair": key, "games": len(games), "first_agent": first, "first_mean_delta": sum(deltas) / len(deltas)})
    return {"schema": "frozen_opponent_league_summary_v1", "games": len(rows), "ranking": ranking, "pairwise": pair_summary}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agents", nargs="+", default=list(DEFAULT_AGENTS))
    parser.add_argument(
        "--seeds",
        type=int,
        default=2,
        help="Number of consecutive matched seeds to run (not a seed value).",
    )
    parser.add_argument("--start-seed", type=int, default=91000)
    parser.add_argument("--workers", type=int, default=4); parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true"); parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--allow-large",
        action="store_true",
        help="Required for leagues above 5,000 games, to prevent accidental huge runs.",
    )
    args = parser.parse_args()
    if len(args.agents) < 2 or args.seeds < 1 or args.workers < 1:
        parser.error("at least two agents, positive seeds and positive workers are required")
    resolved = dict(resolve_opponents(args.agents, RUNS_DIR / "opponents"))
    jobs = []
    for first, second in itertools.combinations(args.agents, 2):
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for first_seat in (0, 1):
                jobs.append({"episode_id": _episode_id(first, second, seed, first_seat), "first": first, "second": second, "first_spec": resolved[first], "second_spec": resolved[second], "seed": seed, "first_seat": first_seat})
    if len(jobs) > 5_000 and not args.allow_large:
        parser.error(
            f"refusing to schedule {len(jobs):,} games without --allow-large; "
            "--seeds is a count, so use --start-seed to set the first seed"
        )
    manifest = {"schema": "frozen_opponent_league_manifest_v1", "agents": args.agents, "seeds": list(range(args.start_seed, args.start_seed + args.seeds)), "both_seats": True, "expected_games": len(jobs), "jobs": jobs}
    manifest_path = args.output.with_suffix(".manifest.json")
    args.output.parent.mkdir(parents=True, exist_ok=True); manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    if args.dry_run:
        print(json.dumps({"manifest": str(manifest_path.resolve()), "expected_games": len(jobs), "agents": args.agents})); return
    done = set()
    if args.resume and args.output.exists():
        done = {json.loads(line)["episode_id"] for line in args.output.read_text(encoding="utf-8").splitlines() if line.strip()}
    pending = [job for job in jobs if job["episode_id"] not in done]
    mode = "a" if args.resume else "w"
    with args.output.open(mode, encoding="utf-8") as stream, concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(_play, job) for job in pending]
        for future in concurrent.futures.as_completed(futures):
            row = future.result()
            if row["first_error_turns"] or row["second_error_turns"]:
                raise RuntimeError(f"agent error in {row['episode_id']}")
            stream.write(json.dumps(row, sort_keys=True) + "\n"); stream.flush()
    rows = [json.loads(line) for line in args.output.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) != len(jobs) or len({row["episode_id"] for row in rows}) != len(jobs):
        raise ValueError("league labels incomplete or duplicate")
    summary_path = args.output.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(_summary(rows, args.agents), indent=2), encoding="utf-8")
    print(json.dumps({"labels": str(args.output.resolve()), "summary": str(summary_path.resolve()), "games": len(rows)}))


if __name__ == "__main__":
    main()
