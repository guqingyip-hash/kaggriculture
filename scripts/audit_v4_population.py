"""Create offline diversity and soft-feasibility reports for a population JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.policy_diversity import audit_population_diversity
from farm_agent.route_feasibility import aggregate_feasibility
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.population.read_text(encoding="utf-8"))
    values = [row["genome"] for row in payload["rows"]]
    result = {
        "source_population": str(args.population),
        "diversity": audit_population_diversity(values),
        "feasibility": aggregate_feasibility([unified_genome_v2_from_dict(value) for value in values]),
        "guardrail": "Offline audit only: it does not modify the current population or running collector.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Audit saved to: {args.output}")


if __name__ == "__main__":
    main()
