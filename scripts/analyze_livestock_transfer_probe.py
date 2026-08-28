"""Summarize an ETO livestock transfer probe without selecting a policy.

The script compares each source-prior arm with ``target_only``.  A genome is
the independent statistical unit: its multiple seeds, seats and opponents are
first averaged, preventing repeated episodes of one genome from looking like
independent strategy discoveries.
"""

import argparse
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean


METRICS = ("final_score", "score_difference")


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _genome_means(rows: list[dict], metric: str) -> dict[str, list[float]]:
    grouped: dict[str, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        grouped[str(row.get("source_arm", "target_only"))][int(row["genome_id"])].append(float(row[metric]))
    return {
        arm: [mean(values) for _, values in sorted(genomes.items())]
        for arm, genomes in grouped.items()
    }


def bootstrap_mean_difference(
    baseline: list[float], candidate: list[float], *, seed: int = 0, samples: int = 2000
) -> tuple[float, float]:
    """Return a percentile bootstrap interval for independent genome means."""
    if not baseline or not candidate:
        return (0.0, 0.0)
    rng = random.Random(seed)
    draws = []
    for _ in range(samples):
        left = mean(rng.choice(candidate) for _ in candidate)
        right = mean(rng.choice(baseline) for _ in baseline)
        draws.append(left - right)
    draws.sort()
    return (
        round(draws[math.floor(0.025 * (samples - 1))], 2),
        round(draws[math.floor(0.975 * (samples - 1))], 2),
    )


def summarize(rows: list[dict]) -> dict:
    by_arm: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_arm[str(row.get("source_arm", "target_only"))].append(row)
    baseline = by_arm.get("target_only", [])
    output = {"episodes": len(rows), "arms": {}}
    for arm, arm_rows in sorted(by_arm.items()):
        result = {
            "episodes": len(arm_rows),
            "genomes": len({int(row["genome_id"]) for row in arm_rows}),
            "agent_error_turns": sum(int(row.get("agent_error_turns", 0)) for row in arm_rows),
            "wins": sum(row.get("outcome") == "win" for row in arm_rows),
            "losses": sum(row.get("outcome") == "loss" for row in arm_rows),
        }
        for metric in METRICS:
            arm_means = _genome_means(arm_rows, metric).get(arm, [])
            base_means = _genome_means(baseline, metric).get("target_only", [])
            result[f"mean_{metric}"] = round(mean(arm_means), 2) if arm_means else None
            if arm != "target_only" and base_means:
                gain = mean(arm_means) - mean(base_means)
                result[f"transfer_gain_{metric}"] = round(gain, 2)
                stable_seed = sum(ord(char) for char in f"{arm}:{metric}")
                result[f"transfer_gain_{metric}_bootstrap_95"] = list(
                    bootstrap_mean_difference(base_means, arm_means, seed=stable_seed)
                )
        output["arms"][arm] = result
    output["complete_for_five_arm_probe"] = (
        len(output["arms"]) == 5
        and len({entry["episodes"] for entry in output["arms"].values()}) == 1
    )
    # An arm may look good in aggregate while losing badly from one seat or to
    # one opponent.  Keep every matched public condition visible before any
    # source prior is promoted into an EA initializer.
    by_condition: dict[tuple[str, int, int], dict[str, list[dict]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for row in rows:
        condition = (str(row.get("opponent", "unknown")), int(row.get("seed", -1)), int(row.get("seat", -1)))
        by_condition[condition][str(row.get("source_arm", "target_only"))].append(row)
    condition_report = {}
    for condition, arms in sorted(by_condition.items()):
        baseline_rows = arms.get("target_only", [])
        baseline_by_metric = {
            metric: mean(_genome_means(baseline_rows, metric).get("target_only", []))
            for metric in METRICS
            if _genome_means(baseline_rows, metric).get("target_only", [])
        }
        entries = {}
        for arm, arm_rows in sorted(arms.items()):
            entry = {"episodes": len(arm_rows)}
            for metric in METRICS:
                values = _genome_means(arm_rows, metric).get(arm, [])
                if values:
                    entry[f"mean_{metric}"] = round(mean(values), 2)
                    if arm != "target_only" and metric in baseline_by_metric:
                        entry[f"gain_{metric}"] = round(mean(values) - baseline_by_metric[metric], 2)
            entries[arm] = entry
        label = f"opponent={condition[0]}|seed={condition[1]}|seat={condition[2]}"
        condition_report[label] = entries
    output["by_matched_condition"] = condition_report
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("episodes", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = summarize(load_rows(args.episodes))
    text = json.dumps(report, indent=2, sort_keys=True)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
