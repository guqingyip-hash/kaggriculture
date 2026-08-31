"""Summarize public daily asset gaps from competitive trace collection."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path


def count(features: dict, key: str) -> int:
    return int((features.get("tile_counts", {}) or {}).get(key, 0))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("trace", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.trace.read_text(encoding="utf-8"))
    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for episode in payload["episodes"]:
        for day in episode["daily_public_observations"]:
            grouped[(episode["opponent"], int(day["day"]))].append(day)

    rows = []
    for (opponent, day), observations in sorted(grouped.items()):
        def average(path: str) -> float:
            values = []
            for obs in observations:
                own, rival = obs["own"], obs["opponent"]
                if path == "cash_gap": values.append(float(own["money"]) - float(rival["money"]))
                elif path == "hands_gap": values.append(len(own["hands"] if isinstance(own.get("hands"), list) else []) - len(rival["hands"] if isinstance(rival.get("hands"), list) else []))
                else:
                    values.append(0.0)
            return sum(values) / len(values)
        # telemetry hands is an integer, so calculate this branch explicitly.
        own_money = sum(float(obs["own"]["money"]) for obs in observations) / len(observations)
        rival_money = sum(float(obs["opponent"]["money"]) for obs in observations) / len(observations)
        metric = {}
        for label, key in (("plants", "PLANT"), ("cows", "ANIMAL_COW"), ("sheep", "ANIMAL_SHEEP"), ("geese", "ANIMAL_GOOSE")):
            metric[f"own_{label}"] = round(sum(count(obs["own"], key) for obs in observations) / len(observations), 2)
            metric[f"opponent_{label}"] = round(sum(count(obs["opponent"], key) for obs in observations) / len(observations), 2)
            metric[f"{label}_gap"] = round(metric[f"own_{label}"] - metric[f"opponent_{label}"], 2)
        own_hands = sum(int(obs["own"]["hands"]) for obs in observations) / len(observations)
        rival_hands = sum(int(obs["opponent"]["hands"]) for obs in observations) / len(observations)
        rows.append({"opponent": opponent, "day": day, "episodes": len(observations),
                     "own_cash": round(own_money, 2), "opponent_cash": round(rival_money, 2), "cash_gap": round(own_money-rival_money, 2),
                     "own_hands": round(own_hands, 2), "opponent_hands": round(rival_hands, 2), "hands_gap": round(own_hands-rival_hands, 2), **metric})
    report = {"kind": "competitive_public_asset_gap_v1", "trace": str(args.trace.resolve()), "daily_rows": rows,
              "caveat": "Two-seat public observations are descriptive benchmark gaps, not causal proof or policy imitation."}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "daily_rows": len(rows)}))


if __name__ == "__main__":
    main()
