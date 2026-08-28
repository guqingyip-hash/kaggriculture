"""Fit a policy-genome surrogate from real rollout labels, never proxy scores."""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.policy_surrogate import fit_ridge


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path,
                        help="JSONL rows with genome + real realized_fitness")
    parser.add_argument("--ridge-lambda", type=float, default=10.0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    model = fit_ridge(rows, args.ridge_lambda)
    model["created_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    model["source_labels"] = args.labels.name
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(model, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "label_count": len(rows),
                      "schema": model["schema"]}, indent=2))


if __name__ == "__main__":
    main()
