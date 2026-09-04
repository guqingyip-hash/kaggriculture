"""Materialize one transparent V4 candidate for each transferred mechanism."""

from dataclasses import asdict
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.execution_genome_v4 import BASELINE_EXECUTION_GENOME_V4
from farm_agent.mechanism_seeds_v4 import MECHANISM_SEEDS_V4


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [
        {"candidate_id": f"probe_{index}_{name}", "generation": 0,
         "source_island": "B", "mechanism_source": name,
         "macro_genome": asdict(macro), "execution_genome": asdict(BASELINE_EXECUTION_GENOME_V4)}
        for index, (name, macro) in enumerate(MECHANISM_SEEDS_V4.items())
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"population_schema": "v4_joint_population_v1", "rows": rows}, indent=2), encoding="utf-8")
    print(f"Mechanism probes saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
