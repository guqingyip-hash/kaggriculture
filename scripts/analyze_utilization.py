"""Measure requested unit-action utilization for candidate policies."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from experiment_agents.balanced8_three_hands import (
    BALANCED8_THREE_HANDS_POLICY,
)
from experiment_agents.fast8_two_hands import FAST8_TWO_HANDS_POLICY
from experiment_agents.one_hand_challenger import ONE_HAND_POLICY
from experiment_agents.two_hand_challenger import TWO_HAND_POLICY
from experiment_agents.land_expansion import LAND_EXPANSION_POLICY
from farm_agent.controller import agent_with_policy
from farm_agent.models import FarmPolicy, ROBUST_W4_C2
from scripts.evaluate import RUNS_DIR, resolve_opponents

MOVE_OPS = {"NORTH", "SOUTH", "EAST", "WEST"}
DIRECT_WORK_OPS = {
    "PLANT", "WATER", "HARVEST", "DROP", "PICKUP", "FERTILIZE",
    "BUILD_COOP", "BUILD_PASTURE", "DIG", "PLACE", "FEED",
    "COLLECT_FERTILIZER", "CARE",
}
POLICIES = {
    "robust0": ROBUST_W4_C2,
    "robust1": ONE_HAND_POLICY,
    "robust2": TWO_HAND_POLICY,
    "balanced3": BALANCED8_THREE_HANDS_POLICY,
    "fast2": FAST8_TWO_HANDS_POLICY,
    "land_finalist": LAND_EXPANSION_POLICY,
}


class ActionCounter:
    """Aggregate requested actions by stable unit role."""

    def __init__(self) -> None:
        self.by_role: dict[str, Counter[str]] = defaultdict(Counter)
        self.market: Counter[str] = Counter()

    def record(self, action: dict[str, list[Any]]) -> None:
        self._record_unit("farmer", action.get("farmer", ["PASS"]))
        for index, hand_action in enumerate(action.get("hands", []), start=1):
            self._record_unit(f"hand_{index}", hand_action)
        for order in action.get("market", []):
            operation = str(order[0]) if order else "EMPTY"
            self.market[operation] += 1

    def _record_unit(self, role: str, action: list[Any]) -> None:
        operation = str(action[0]) if action else "EMPTY"
        self.by_role[role][operation] += 1

    def summary(self) -> dict[str, object]:
        roles = {}
        for role, operations in sorted(self.by_role.items()):
            total = sum(operations.values())
            passes = operations.get("PASS", 0)
            moves = sum(operations.get(op, 0) for op in MOVE_OPS)
            direct_work = sum(operations.get(op, 0) for op in DIRECT_WORK_OPS)
            roles[role] = {
                "action_opportunities": total,
                "active_rate": round((total - passes) / total, 4) if total else 0.0,
                "pass_rate": round(passes / total, 4) if total else 0.0,
                "move_rate": round(moves / total, 4) if total else 0.0,
                "direct_work_rate": round(direct_work / total, 4) if total else 0.0,
                "operations": dict(sorted(operations.items())),
            }
        return {
            "roles": roles,
            "market_operations": dict(sorted(self.market.items())),
        }


def analyze_policy(
    policy: FarmPolicy,
    opponents: list[tuple[str, str]],
    seeds: list[int],
) -> dict[str, object]:
    aggregate = ActionCounter()
    scores: list[float] = []
    for _, opponent_spec in opponents:
        for seed in seeds:
            for seat in (0, 1):
                game_counter = ActionCounter()

                def candidate(obs):
                    action = agent_with_policy(obs, policy)
                    game_counter.record(action)
                    return action

                env = make(
                    "kaggriculture",
                    configuration={"episodeSteps": 720, "seed": seed},
                    debug=False,
                )
                agents = (
                    [candidate, opponent_spec]
                    if seat == 0
                    else [opponent_spec, candidate]
                )
                env.run(agents)
                scores.append(float(env.steps[-1][seat].reward or 0.0))
                for role, operations in game_counter.by_role.items():
                    aggregate.by_role[role].update(operations)
                aggregate.market.update(game_counter.market)
    result = aggregate.summary()
    result["games"] = len(scores)
    result["mean_score"] = round(sum(scores) / len(scores), 2)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--policies",
        nargs="+",
        choices=tuple(POLICIES),
        default=["balanced3", "fast2"],
    )
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--start-seed", type=int, default=9500)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("seeds must be positive")

    opponents = resolve_opponents(
        ["k002_champion", "k003_mixed", "k003_carrot"],
        RUNS_DIR / "opponents",
    )
    seeds = list(range(args.start_seed, args.start_seed + args.seeds))
    results = {
        name: analyze_policy(POLICIES[name], opponents, seeds)
        for name in args.policies
    }
    report = {
        "metadata": {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "policies": args.policies,
            "seeds": seeds,
            "opponents": [name for name, _ in opponents],
            "metric_scope": "requested actions; not environment-confirmed effects",
        },
        "results": results,
    }
    RUNS_DIR.mkdir(exist_ok=True)
    output = RUNS_DIR / f"utilization_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Report saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
