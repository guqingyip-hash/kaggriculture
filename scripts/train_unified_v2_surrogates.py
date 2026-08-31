"""Fit V2 regression, win-classification and ranking surrogate artifacts."""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.unified_surrogate_v2 import fit_bundle


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows or any(row.get("policy_schema_version") != "unified_v2" for row in rows):
        raise ValueError("labels must be homogeneous unified_v2 rows")
    artifact = fit_bundle(rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "labels": len(rows)}))


if __name__ == "__main__":
    main()
