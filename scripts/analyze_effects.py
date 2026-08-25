"""Measure environment-confirmed work instead of requested non-PASS actions."""

import argparse
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.effect_audit import TransitionAuditor
from scripts.evaluate import RUNS_DIR, resolve_opponents


def load_agent(path: Path):
    spec = importlib.util.spec_from_file_location(
        f"effect_agent_{path.stem}", path.resolve()
    )
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load agent: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.agent


def play(agent_path: Path, opponent_name: str, opponent: str, seed: int, seat: int):
    base_agent = load_agent(agent_path)
    auditor = TransitionAuditor()

    def instrumented(obs):
        auditor.observe(obs)
        action = base_agent(obs)
        auditor.submit(action)
        return action

    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 720, "seed": seed},
        debug=False,
    )
    env.run(
        [instrumented, opponent]
        if seat == 0 else [opponent, instrumented]
    )
    final = env.steps[-1]
    return {
        "opponent": opponent_name,
        "seed": seed,
        "seat": seat,
        "score": float(final[seat].reward or 0.0),
        "opponent_score": float(final[1 - seat].reward or 0.0),
        "status": str(final[seat].status),
        "effects": auditor.summary(),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--agent", type=Path,
        default=PROJECT_ROOT / "experiment_agents" / "global_scheduler_v5.py",
    )
    parser.add_argument("--opponents", nargs="+", default=["starter"])
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=24100)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    agent_path = (
        args.agent.resolve()
        if args.agent.is_absolute()
        else (PROJECT_ROOT / args.agent).resolve()
    )
    if not agent_path.is_file():
        parser.error(f"agent file does not exist: {agent_path}")
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    games = [
        play(agent_path, opponent_name, opponent, seed, seat)
        for opponent_name, opponent in opponents
        for seed in range(args.start_seed, args.start_seed + args.seeds)
        for seat in (0, 1)
    ]
    report = {
        "metadata": {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "agent": agent_path.relative_to(PROJECT_ROOT).as_posix(),
            "opponents": args.opponents,
            "start_seed": args.start_seed,
            "seed_count": args.seeds,
            "metric": "environment-confirmed transitions",
        },
        "games": games,
    }
    output = args.output or (
        RUNS_DIR / f"effects_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps([game["effects"] for game in games], indent=2))
    print(f"Effect report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
