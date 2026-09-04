"""Generate a broad, legal execution-only EA population.

High-level policy IDs are supplied separately by the execution experiment
manifest.  This script deliberately produces both weak and strong schedulers:
low-fitness outcomes are useful labels for an execution surrogate.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.execution_genome import random_execution_genome_v3


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=200)
    parser.add_argument("--seed", type=int, default=88001)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.size < 4:
        raise ValueError("execution population size must be at least four")
    rng = random.Random(args.seed)
    rows = [
        {
            "execution_genome_id": index,
            "source_arm": "execution_v3_random_initialization",
            "generation": 0,
            "execution_genome": asdict(random_execution_genome_v3(rng)),
        }
        for index in range(args.size)
    ]
    payload = {
        "population_schema": "execution_genome_v3_population_v1",
        "seed": args.seed,
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"population": str(args.output.resolve()), "size": len(rows)}))


if __name__ == "__main__":
    main()
