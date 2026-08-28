"""Report refined PASS causes from an existing action-value trace report.

Run ``trace_action_value.py --keep-trace`` first.  This script is deliberately
post-processing only and never changes a policy's action selection.
"""

import argparse
import json
from collections import Counter
from pathlib import Path


def summarize(trace_report: dict) -> dict:
    """Aggregate coarse and unit-reachable PASS categories from a trace."""
    aggregate = Counter(trace_report.get("aggregate_category_counts", {}))
    details = Counter()
    for episode in trace_report.get("episodes", []):
        details.update(episode.get("pass_detail_counts", {}))
    return {
        "existing_pass_avoidable": aggregate.get("pass_avoidable", 0),
        "existing_pass_unavoidable": aggregate.get("pass_unavoidable", 0),
        "unit_reachability": dict(sorted(details.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("trace_report", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = summarize(json.loads(args.trace_report.read_text(encoding="utf-8")))
    text = json.dumps(report, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
