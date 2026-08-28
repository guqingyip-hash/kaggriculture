"""Reproducible multi-opponent evaluation for Kaggriculture agents."""

import argparse
import json
import re
import subprocess
import sys
import time
import math
import hashlib
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean, median

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
DEFAULT_AGENT = PROJECT_ROOT / "main.py"
RUNS_DIR = PROJECT_ROOT / "runs"
BUILT_IN_OPPONENTS = ("pass", "random", "starter")
CHAMPION_NAME = "k002_champion"
CHAMPION_REVISION = "2bce896"
K003_REVISION = "74f200d"
FROZEN_POLICY_OPPONENTS = {
    "k003_mixed": (K003_REVISION, "MIXED_2X2"),
    "k003_carrot": (K003_REVISION, "CARROT_4"),
}
STRONG_POOL_REVISION = "5034026"
FROZEN_ENTRYPOINT_OPPONENTS = {
    "k004_robust": (STRONG_POOL_REVISION,
                    "experiment_agents/ga_robust_3102.py"),
    "k005_fast": (STRONG_POOL_REVISION,
                  "experiment_agents/fast8_two_hands.py"),
    "k005_balanced": (STRONG_POOL_REVISION,
                      "experiment_agents/balanced8_three_hands.py"),
    "k006_economic": (STRONG_POOL_REVISION,
                      "experiment_agents/economic_goose.py"),
}
LOCAL_COMPETITIVE_OPPONENTS = {
    "local_high_value": "experiment_agents/opponent_high_value.py",
    "local_melon_sheep": "experiment_agents/opponent_melon_sheep.py",
    "local_supply_pressure": "experiment_agents/opponent_supply_pressure.py",
    "local_scarcity": "experiment_agents/opponent_scarcity.py",
    "modern_hold_release": "experiment_agents/opponent_hold_release.py",
    "modern_global_v5": "experiment_agents/global_scheduler_v5.py",
    "modern_town_demand": "experiment_agents/opponent_town_demand.py",
    "modern_market_scarcity": "experiment_agents/opponent_market_scarcity.py",
    "modern_optimization": "experiment_agents/optimization_candidate.py",
    "frozen_notebook_public_state": "experiment_agents/notebook_public_state_multi_route.py",
    "frozen_notebook_shop_guard": "experiment_agents/notebook_adaptive_shop_guard.py",
    "frozen_notebook_v16_premium_market": "experiment_agents/notebook_v16_premium_market.py",
    "frozen_notebook_v17_market_storage": "experiment_agents/notebook_v17_market_storage.py",
    "frozen_notebook_v20_adaptive_multiroute": "experiment_agents/notebook_v20_adaptive_multiroute.py",
    "frozen_notebook_v21_route_portfolio": "experiment_agents/notebook_v21_route_portfolio.py",
}
MODERN_OPPONENTS = (
    "local_high_value",
    "local_melon_sheep",
    "local_supply_pressure",
    "local_scarcity",
    "modern_hold_release",
    "modern_global_v5",
    "modern_town_demand",
    "modern_market_scarcity",
    "modern_optimization",
    "frozen_notebook_public_state",
    "frozen_notebook_shop_guard",
    "frozen_notebook_v16_premium_market",
    "frozen_notebook_v17_market_storage",
    "frozen_notebook_v20_adaptive_multiroute",
    "frozen_notebook_v21_route_portfolio",
)
OPPONENT_CHOICES = (
    *BUILT_IN_OPPONENTS,
    CHAMPION_NAME,
    *FROZEN_POLICY_OPPONENTS,
    *FROZEN_ENTRYPOINT_OPPONENTS,
    *LOCAL_COMPETITIVE_OPPONENTS,
)


def report_path(path: Path) -> str:
    """Avoid storing a user's absolute local project path in reports."""

    try:
        return str(path.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return path.name


def opponent_fingerprint(name: str, spec: str) -> str:
    path = Path(spec)
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    return f"builtin:{name}"


def materialize_git_agent(
    revision: str,
    output_dir: Path,
    policy_name: str | None = None,
) -> Path:
    """Extract an immutable agent snapshot from Git into an ignored run folder."""

    result = subprocess.run(
        ["git", "show", f"{revision}:main.py"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        message = result.stderr.strip() or "unknown git error"
        raise RuntimeError(f"Could not load champion revision {revision}: {message}")
    source = result.stdout
    suffix = "champion"
    if policy_name is not None:
        marker = "POLICY = WHEAT_4"
        if marker in source:
            source = source.replace(marker, f"POLICY = {policy_name}", 1)
        elif re.search(r"^POLICY\s*=\s*\w+\s*$", source, flags=re.MULTILINE):
            source = re.sub(
                r"^POLICY\s*=\s*\w+\s*$",
                f"POLICY = {policy_name}",
                source,
                count=1,
                flags=re.MULTILINE,
            )
        else:
            raise RuntimeError(
                f"Revision {revision} does not expose a replaceable POLICY"
            )
        suffix = policy_name.lower()

    if "from farm_agent" in source or "import farm_agent" in source:
        snapshot_root = output_dir / f"{suffix}_{revision}"
        snapshot_root.mkdir(parents=True, exist_ok=True)
        snapshot = snapshot_root / "main.py"
        snapshot.write_text(source, encoding="utf-8")
        tree = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", revision, "farm_agent"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if tree.returncode != 0:
            raise RuntimeError(
                f"Could not list farm_agent package at revision {revision}"
            )
        package_files = [
            path for path in tree.stdout.splitlines()
            if path.startswith("farm_agent/") and path.endswith(".py")
        ]
        if not package_files:
            raise RuntimeError(
                f"Revision {revision} imports farm_agent but contains no package files"
            )
        for relative_path in package_files:
            package_source = subprocess.run(
                ["git", "show", f"{revision}:{relative_path}"],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            if package_source.returncode != 0:
                raise RuntimeError(
                    f"Could not extract {relative_path} at revision {revision}"
                )
            destination = snapshot_root / Path(relative_path)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(package_source.stdout, encoding="utf-8")
        return snapshot

    output_dir.mkdir(parents=True, exist_ok=True)
    snapshot = output_dir / f"{suffix}_{revision}.py"
    snapshot.write_text(source, encoding="utf-8")
    return snapshot


def materialize_git_entrypoint(
    revision: str, relative_entrypoint: str, output_dir: Path
) -> Path:
    """Materialize an immutable historical wrapper plus its local imports."""
    snapshot_root = output_dir / f"entry_{Path(relative_entrypoint).stem}_{revision}"
    snapshot_root.mkdir(parents=True, exist_ok=True)

    def extract(relative_path: str, destination: Path) -> None:
        result = subprocess.run(
            ["git", "show", f"{revision}:{relative_path}"],
            cwd=PROJECT_ROOT, capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Could not extract {relative_path} at revision {revision}"
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(result.stdout, encoding="utf-8")

    entrypoint = snapshot_root / "agent.py"
    extract(relative_entrypoint, entrypoint)
    extract("main.py", snapshot_root / "main.py")

    tree = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", revision, "farm_agent"],
        cwd=PROJECT_ROOT, capture_output=True, text=True, check=False,
    )
    if tree.returncode != 0:
        raise RuntimeError(f"Could not list farm_agent at revision {revision}")
    for relative_path in tree.stdout.splitlines():
        if relative_path.startswith("farm_agent/") and relative_path.endswith(".py"):
            extract(relative_path, snapshot_root / relative_path)
    return entrypoint


def resolve_opponents(names: list[str], snapshot_dir: Path) -> list[tuple[str, str]]:
    resolved: list[tuple[str, str]] = []
    for name in names:
        if name == CHAMPION_NAME:
            path = materialize_git_agent(CHAMPION_REVISION, snapshot_dir)
            resolved.append((name, str(path.resolve())))
        elif name in FROZEN_POLICY_OPPONENTS:
            revision, policy_name = FROZEN_POLICY_OPPONENTS[name]
            path = materialize_git_agent(revision, snapshot_dir, policy_name)
            resolved.append((name, str(path.resolve())))
        elif name in FROZEN_ENTRYPOINT_OPPONENTS:
            revision, relative_entrypoint = FROZEN_ENTRYPOINT_OPPONENTS[name]
            path = materialize_git_entrypoint(
                revision, relative_entrypoint, snapshot_dir
            )
            resolved.append((name, str(path.resolve())))
        elif name in LOCAL_COMPETITIVE_OPPONENTS:
            path = PROJECT_ROOT / LOCAL_COMPETITIVE_OPPONENTS[name]
            resolved.append((name, str(path.resolve())))
        else:
            resolved.append((name, name))
    return resolved


def play_game(
    agent_path: Path,
    opponent_name: str,
    opponent_spec: str,
    seed: int,
    seat: int,
) -> dict[str, object]:
    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 720, "seed": seed},
        debug=False,
    )
    agent_spec = str(agent_path.resolve())
    agents = [agent_spec, opponent_spec] if seat == 0 else [opponent_spec, agent_spec]
    started = time.perf_counter()
    env.run(agents)
    elapsed = time.perf_counter() - started

    final_step = env.steps[-1]
    own = final_step[seat]
    rival = final_step[1 - seat]
    own_score = float(own.reward or 0.0)
    rival_score = float(rival.reward or 0.0)
    agent_error_turns = sum(
        bool(turn_logs[seat].get("stderr", ""))
        for turn_logs in env.logs
        if isinstance(turn_logs, list) and len(turn_logs) > seat
    )
    if agent_error_turns:
        first_error = next(
            turn_logs[seat]["stderr"]
            for turn_logs in env.logs
            if isinstance(turn_logs, list)
            and len(turn_logs) > seat
            and turn_logs[seat].get("stderr", "")
        )
        raise RuntimeError(
            f"Agent failed in {agent_error_turns} turn(s) against {opponent_name}:\n"
            f"{first_error}"
        )
    return {
        "opponent": opponent_name,
        "seed": seed,
        "seat": seat,
        "score": own_score,
        "opponent_score": rival_score,
        "score_difference": own_score - rival_score,
        "outcome": "win" if own_score > rival_score else "loss" if own_score < rival_score else "tie",
        "status": str(own.status),
        "agent_error_turns": agent_error_turns,
        "elapsed_seconds": round(elapsed, 6),
    }


def summarize(records: list[dict[str, object]]) -> dict[str, object]:
    scores = [float(record["score"]) for record in records]
    differences = [float(record["score_difference"]) for record in records]
    elapsed = [float(record["elapsed_seconds"]) for record in records]
    wins = sum(record["outcome"] == "win" for record in records)
    losses = sum(record["outcome"] == "loss" for record in records)
    ties = len(records) - wins - losses

    def percentile(values: list[float], quantile: float) -> float:
        if not values:
            return 0.0
        ordered = sorted(values)
        index = (len(ordered) - 1) * quantile
        lower = math.floor(index)
        upper = math.ceil(index)
        if lower == upper:
            return ordered[lower]
        weight = index - lower
        return ordered[lower] * (1 - weight) + ordered[upper] * weight

    tail_size = max(1, math.ceil(len(scores) * 0.2)) if scores else 0
    return {
        "games": len(records),
        "completed": sum(record["status"] == "DONE" for record in records),
        "agent_error_turns": sum(int(record.get("agent_error_turns", 0)) for record in records),
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "win_rate": round(wins / len(records), 4) if records else 0.0,
        "non_loss_rate": round((wins + ties) / len(records), 4) if records else 0.0,
        "mean_score": round(mean(scores), 2) if scores else 0.0,
        "median_score": round(median(scores), 2) if scores else 0.0,
        "min_score": min(scores) if scores else 0.0,
        "max_score": max(scores) if scores else 0.0,
        "score_p10": round(percentile(scores, 0.1), 2),
        "worst_20pct_mean_score": round(mean(sorted(scores)[:tail_size]), 2) if scores else 0.0,
        "mean_score_difference": round(mean(differences), 2) if differences else 0.0,
        "score_difference_p10": round(percentile(differences, 0.1), 2),
        "worst_20pct_mean_difference": (
            round(mean(sorted(differences)[:tail_size]), 2) if differences else 0.0
        ),
        "mean_game_seconds": round(mean(elapsed), 4) if elapsed else 0.0,
    }


def build_report(records: list[dict[str, object]], metadata: dict[str, object]) -> dict[str, object]:
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for record in records:
        grouped[str(record["opponent"])].append(record)
    return {
        "metadata": metadata,
        "overall": summarize(records),
        "by_opponent": {name: summarize(group) for name, group in sorted(grouped.items())},
        "games": records,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", type=Path, default=DEFAULT_AGENT)
    parser.add_argument("--opponents", nargs="+", choices=OPPONENT_CHOICES,
                        default=list(BUILT_IN_OPPONENTS))
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--start-seed", type=int, default=42)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--modern-pool", action="store_true",
        help="Use the current diverse local opponent pool.",
    )
    args = parser.parse_args()

    if args.seeds <= 0:
        parser.error("--seeds must be positive")
    if not args.agent.is_file():
        parser.error(f"agent file does not exist: {args.agent}")

    selected_opponents = list(MODERN_OPPONENTS) if args.modern_pool else args.opponents
    snapshot_dir = RUNS_DIR / "opponents"
    opponents = resolve_opponents(selected_opponents, snapshot_dir)
    records = [
        play_game(args.agent, opponent_name, opponent_spec, seed, seat)
        for opponent_name, opponent_spec in opponents
        for seed in range(args.start_seed, args.start_seed + args.seeds)
        for seat in (0, 1)
    ]
    metadata = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "agent": report_path(args.agent),
        "opponents": selected_opponents,
        "opponent_fingerprints": {
            name: opponent_fingerprint(name, spec) for name, spec in opponents
        },
        "start_seed": args.start_seed,
        "seed_count": args.seeds,
        "seats": [0, 1],
        "episode_steps": 720,
    }
    report = build_report(records, metadata)
    output = args.output
    if output is None:
        RUNS_DIR.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output = RUNS_DIR / f"evaluation_{stamp}.json"
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report["overall"], indent=2))
    print(json.dumps(report["by_opponent"], indent=2))
    print(f"Report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
