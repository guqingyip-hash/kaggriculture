"""Write a compact, reproducible audit for a completed unified label set."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("--expected", type=int, required=True)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    duplicate_count = len(rows) - len({row["episode_id"] for row in rows})
    by_opponent: dict[str, list[dict]] = defaultdict(list)
    by_genome: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        by_opponent[str(row["opponent"])].append(row)
        by_genome[int(row["genome_id"])].append(row)

    def summary(group: list[dict]) -> dict[str, float | int]:
        margins = [float(row["score_difference"]) for row in group]
        return {
            "games": len(group),
            "mean_margin": round(mean(margins), 3),
            "win_rate": round(sum(value > 0 for value in margins) / len(margins), 4),
            "best_margin": max(margins),
        }

    report = {
        "stage": args.stage,
        "labels": str(args.labels.resolve()),
        "expected_rows": args.expected,
        "actual_rows": len(rows),
        "complete": len(rows) == args.expected,
        "duplicate_episode_ids": duplicate_count,
        "agent_error_turns_total": sum(int(row.get("agent_error_turns", 0)) for row in rows),
        "overall": summary(rows),
        "by_opponent": {name: summary(group) for name, group in sorted(by_opponent.items())},
        "top_genomes": [
            {"genome_id": genome_id, **summary(group)}
            for genome_id, group in sorted(by_genome.items(), key=lambda pair: mean(float(row["score_difference"]) for row in pair[1]), reverse=True)[:12]
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("stage", "actual_rows", "complete", "agent_error_turns_total", "overall")}, indent=2))


if __name__ == "__main__":
    main()
