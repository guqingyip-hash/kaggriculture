"""Matched evaluator for explicit capital-compounding route contracts.

Use this before expanding the EA search space.  It compares whole macro routes
under the same opponents, seeds and seats; it does not promote any route.
"""

import argparse
import json
import sys
from pathlib import Path
from statistics import mean
from typing import Any, Callable

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.controller import act_with_policy
from farm_agent.memory import memory_for_player
from farm_agent.stage_contract import RouteContract, available_routes, route_by_name
from farm_agent.state import AgentState
from scripts.evaluate import RUNS_DIR, resolve_opponents
from scripts.evolve_policy import robust_fitness


def route_agent(route: RouteContract) -> Callable[[dict[str, Any]], dict[str, list[Any]]]:
    """Compile a route contract into an in-process Kaggle agent callable."""
    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        state = AgentState.from_observation(obs)
        memory = memory_for_player(state.player)
        memory.observe(obs)
        decision = route.decide(state)
        action = act_with_policy(obs, state, decision.stage.policy)
        memory.record_submission(action)
        return action
    return agent


def evaluate(route: RouteContract, opponents, seeds: list[int]) -> dict[str, Any]:
    scores, differences, errors = [], [], 0
    for opponent_name, opponent in opponents:
        for seed in seeds:
            for seat in (0, 1):
                env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
                candidate = route_agent(route)
                env.run([candidate, opponent] if seat == 0 else [opponent, candidate])
                own, rival = env.steps[-1][seat], env.steps[-1][1 - seat]
                errors += sum(bool(log[seat].get("stderr", "")) for log in env.logs
                              if isinstance(log, list) and len(log) > seat)
                scores.append(float(own.reward or 0.0))
                differences.append(float(own.reward or 0.0) - float(rival.reward or 0.0))
                print(f"route={route.name} opponent={opponent_name} seed={seed} seat={seat} score={scores[-1]:.0f} diff={differences[-1]:.0f}")
    return {
        "route": route.name, "games": len(scores), "agent_error_turns": errors,
        "mean_score": round(mean(scores), 2), **robust_fitness(differences),
        "win_rate": round(sum(value > 0 for value in differences) / len(differences), 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--routes", nargs="+", default=[route.name for route in available_routes()])
    parser.add_argument("--opponents", nargs="+", default=["frozen_notebook_v16_premium_market", "frozen_notebook_v17_market_storage"])
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=34100)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    routes = [route_by_name(name) for name in args.routes]
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    report = {
        "routes": [evaluate(route, opponents, list(range(args.start_seed, args.start_seed + args.seeds))) for route in routes],
        "protocol": {"opponents": [name for name, _ in opponents], "seeds": args.seeds, "start_seed": args.start_seed, "both_seats": True},
        "promotion_rule": "No route is promotable without a matched held-out improvement in win rate and lower-tail score difference.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Report saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
