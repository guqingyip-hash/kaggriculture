"""Generate the next surrogate-assisted generation of the island EA."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.island_ea import ISLAND_NAMES, IslandPopulationManager
from farm_agent.unified_genome_v2 import SCHEMA_VERSION


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("surrogate", type=Path)
    parser.add_argument("--size", type=int, default=500)
    parser.add_argument("--seed", type=int, default=63301)
    parser.add_argument("--generation", type=int, default=1)
    parser.add_argument("--migration-count", type=int, default=1)
    parser.add_argument("--fixed-executor", default="E2_transport_chain")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.size < len(ISLAND_NAMES):
        parser.error(f"--size must be at least {len(ISLAND_NAMES)}")
    labels = read_jsonl(args.labels)
    surrogate = json.loads(args.surrogate.read_text(encoding="utf-8"))
    manager = IslandPopulationManager(fixed_executor=args.fixed_executor)
    rows = manager.next_population(
        labels,
        size=args.size,
        seed=args.seed,
        generation=args.generation,
        surrogate=surrogate,
        migration_count=args.migration_count,
    )
    payload = {
        "kind": "unified_v2_island_evolved_population",
        "policy_schema_version": SCHEMA_VERSION,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "seed": args.seed,
        "generation": args.generation,
        "size": len(rows),
        "fixed_executor": args.fixed_executor,
        "islands": list(ISLAND_NAMES),
        "island_counts": {
            island: sum(row["island_id"] == island for row in rows)
            for island in ISLAND_NAMES
        },
        "labels": str(args.labels.resolve()),
        "surrogate": str(args.surrogate.resolve()),
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(args.output.resolve()),
        "size": len(rows),
        "generation": args.generation,
        "fixed_executor": args.fixed_executor,
        "island_counts": payload["island_counts"],
    }, indent=2))


if __name__ == "__main__":
    main()

