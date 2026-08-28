"""Collect a resumable, sharded Gate 2 counterfactual corpus.

Each (opponent, seed, seat) task is written to its own JSONL file. This makes
long local collection restartable: completed tasks are preserved and only
missing shards run again. A merged JSONL and manifest are produced only after
all requested shards succeed.

The script is intentionally an offline data tool. It never imports `main.py`
as a submission target and does not change the promoted policy.
"""

import argparse
import concurrent.futures
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.evaluate import MODERN_OPPONENTS, RUNS_DIR, resolve_opponents
from scripts.generate_counterfactual_dataset import run_episode


def task_name(opponent: str, seed: int, seat: int) -> str:
    return f"{opponent}__seed{seed}__seat{seat}.jsonl"


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    temporary = path.with_suffix(".jsonl.partial")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    temporary.replace(path)


def collect_one(task: tuple[str, str, int, int, tuple[int, ...], int, int | None, str]) -> dict[str, Any]:
    """Process-pool worker. All values are serialization-safe primitives."""
    opponent_name, opponent_spec, seed, seat, days, episode_steps, intervention_steps, output_text = task
    output = Path(output_text)
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        rows = run_episode(
            opponent_name,
            opponent_spec,
            seed=seed,
            seat=seat,
            decision_days=set(days),
            episode_steps=episode_steps,
            intervention_steps=intervention_steps,
        )
        write_rows(output, rows)
        return {
            "task": output.name,
            "opponent": opponent_name,
            "seed": seed,
            "seat": seat,
            "status": "completed",
            "started_at": started,
            "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "rows": len(rows),
        }
    except Exception as error:  # Report failures; the parent keeps other shards.
        return {
            "task": output.name,
            "opponent": opponent_name,
            "seed": seed,
            "seat": seat,
            "status": "failed",
            "started_at": started,
            "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "error": repr(error),
        }


def read_rows(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--opponents", nargs="+", default=list(MODERN_OPPONENTS))
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--start-seed", type=int, default=25200)
    parser.add_argument("--decision-days", default="0,8,16,23")
    parser.add_argument("--episode-steps", type=int, default=720)
    parser.add_argument("--intervention-steps", type=int, default=None)
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.seeds < 1 or args.workers < 1:
        parser.error("--seeds and --workers must be positive")
    if args.intervention_steps is not None and args.intervention_steps < 1:
        parser.error("--intervention-steps must be positive")
    days = tuple(sorted({int(value) for value in args.decision_days.split(",")}))
    if not days or any(day < 0 or day > 29 for day in days):
        parser.error("--decision-days must contain days in [0, 29]")

    shards = args.output_dir / "shards"
    shards.mkdir(parents=True, exist_ok=True)
    resolved = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    tasks = []
    skipped = []
    for opponent_name, opponent_spec in resolved:
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                output = shards / task_name(opponent_name, seed, seat)
                if args.resume and output.exists() and read_rows(output):
                    skipped.append(output.name)
                    continue
                tasks.append((
                    opponent_name, opponent_spec, seed, seat, days,
                    args.episode_steps, args.intervention_steps, str(output.resolve()),
                ))

    manifest: dict[str, Any] = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "schema_version": 1,
        "label_semantics": (
            "commit_plan_to_episode_end"
            if args.intervention_steps is None
            else f"intervene_{args.intervention_steps}_steps_then_replan"
        ),
        "intervention_steps": args.intervention_steps,
        "opponents": args.opponents,
        "start_seed": args.start_seed,
        "seed_count": args.seeds,
        "decision_days": list(days),
        "episode_steps": args.episode_steps,
        "workers": args.workers,
        "skipped_existing_shards": skipped,
        "tasks": [],
        "crn_caveat": (
            "weed draws scale with empty-tile count; divergent branches may "
            "desync later weed/shop draws"
        ),
    }
    print(f"tasks={len(tasks)} skipped={len(skipped)} workers={args.workers}")
    if tasks and args.workers == 1:
        # The sequential path is deliberately first-class. It works on Windows
        # installations that disallow multiprocessing pipes and remains fully
        # resumable through the per-task shard files.
        for task in tasks:
            result = collect_one(task)
            manifest["tasks"].append(result)
            print(json.dumps(result, sort_keys=True))
    elif tasks:
        try:
            with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
                futures = [pool.submit(collect_one, task) for task in tasks]
                for future in concurrent.futures.as_completed(futures):
                    result = future.result()
                    manifest["tasks"].append(result)
                    print(json.dumps(result, sort_keys=True))
        except PermissionError:
            # Some locked-down Windows environments deny multiprocessing pipes.
            # Correctness and restartability matter more than parallel speed.
            print("parallel workers unavailable; falling back to sequential collection")
            for task in tasks:
                result = collect_one(task)
                manifest["tasks"].append(result)
                print(json.dumps(result, sort_keys=True))

    all_shards = sorted(shards.glob("*.jsonl"))
    failed = [task for task in manifest["tasks"] if task["status"] == "failed"]
    expected = len(resolved) * args.seeds * 2
    if failed or len(all_shards) != expected:
        manifest["status"] = "incomplete"
        manifest["completed_shards"] = len(all_shards)
        manifest["expected_shards"] = expected
    else:
        merged = args.output_dir / "counterfactual_corpus.jsonl"
        temporary = merged.with_suffix(".jsonl.partial")
        rows = 0
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            for shard in all_shards:
                contents = shard.read_text(encoding="utf-8")
                handle.write(contents)
                rows += sum(1 for line in contents.splitlines() if line.strip())
        temporary.replace(merged)
        manifest["status"] = "complete"
        manifest["completed_shards"] = len(all_shards)
        manifest["expected_shards"] = expected
        manifest["rows"] = rows
        manifest["merged_dataset"] = str(
            merged.resolve().relative_to(PROJECT_ROOT.resolve())
        )

    manifest["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    manifest_path = args.output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    if manifest["status"] != "complete":
        raise SystemExit("collection incomplete; rerun with --resume")


if __name__ == "__main__":
    main()
