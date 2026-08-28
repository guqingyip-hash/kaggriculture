"""Generate a deterministic legal livestock-genome population."""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.livestock_search import genome_dict, initial_livestock_population


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, required=True)
    parser.add_argument("--seed", type=int, default=32900)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    genomes = initial_livestock_population(args.size, seed=args.seed)
    payload = {
        "schema_version": 1,
        "population_seed": args.seed,
        "rows": [
            {"genome_id": index, "genome": genome_dict(genome)}
            for index, genome in enumerate(genomes)
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Generated {len(genomes)} genomes: {args.output.resolve()}")


if __name__ == "__main__":
    main()
