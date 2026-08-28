"""Extract static day-level production schedules from frozen V16/V17 routes."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from experiment_agents import notebook_v16_premium_market, notebook_v17_market_storage


ROUTES = {
    "v16_premium_market": notebook_v16_premium_market._MODULE,
    "v17_market_storage": notebook_v17_market_storage._MODULE,
}


def profile_actions(actions: list[dict[str, Any]]) -> dict[str, Any]:
    days: dict[str, Counter[str]] = defaultdict(Counter)
    total: Counter[str] = Counter()
    first_seen: dict[str, int] = {}
    for step, action in enumerate(actions):
        day = str(step // 24)
        for unit_action in [action.get("farmer", ["PASS"]), *(action.get("hands", []) or [])]:
            operation = str(unit_action[0]) if unit_action else "EMPTY"
            if operation != "PASS":
                days[day][operation] += 1
                total[operation] += 1
                first_seen.setdefault(operation, step)
        for order in action.get("market", []) or []:
            operation = str(order[0]) if order else "EMPTY"
            item = str(order[1]) if len(order) > 1 else ""
            label = f"MARKET:{operation}:{item}"
            days[day][label] += 1
            total[label] += 1
            first_seen.setdefault(label, step)
    return {
        "steps": len(actions),
        "total_operations": dict(sorted(total.items())),
        "first_seen_step": dict(sorted(first_seen.items())),
        "daily_operations": {day: dict(sorted(counter.items())) for day, counter in sorted(days.items(), key=lambda item: int(item[0]))},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = {
        name: profile_actions(list(getattr(module, "_ACTIONS")))
        for name, module in ROUTES.items()
    }
    text = json.dumps(report, indent=2, sort_keys=True)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
