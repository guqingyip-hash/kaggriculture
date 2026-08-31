"""Generate a versioned V2 population for surrogate data collection."""

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.unified_genome_v2 import (
    BASELINE_UNIFIED_GENOME_V2,
    SCHEMA_VERSION,
    genome_dict_v2,
    random_unified_genome_v2,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=100)
    parser.add_argument("--seed", type=int, default=40000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.size < 2:
        parser.error("--size must be at least 2")
    rng = random.Random(args.seed)
    genomes = [BASELINE_UNIFIED_GENOME_V2]
    while len(genomes) < args.size:
        candidate = random_unified_genome_v2(rng)
        if candidate not in genomes:
            genomes.append(candidate)
    payload = {
        "kind": "unified_policy_population",
        "policy_schema_version": SCHEMA_VERSION,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "seed": args.seed,
        "rows": [
            {"genome_id": index, "genome": genome_dict_v2(genome)}
            for index, genome in enumerate(genomes)
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "count": len(genomes)}))


if __name__ == "__main__":
    main()
