"""Create a four-island V4 population with auditable source proportions."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.execution_genome import execution_genome_v3_from_dict
from farm_agent.execution_genome_v4 import (
    BASELINE_EXECUTION_GENOME_V4, crossover_execution_genome_v4,
    migrate_v3_execution_to_v4, mutate_execution_genome_v4, random_execution_genome_v4,
)
from farm_agent.macro_genome_v4 import (
    BASELINE_MACRO_GENOME_V4, crossover_macro_genome_v4, migrate_v2_to_v4,
    mutate_macro_genome_v4, random_macro_genome_v4,
)
from farm_agent.mechanism_seeds_v4 import MECHANISM_SEEDS_V4
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict


def load_v3_macros(path: Path | None) -> list:
    if path is None or not path.exists():
        return [BASELINE_MACRO_GENOME_V4]
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("panels", payload.get("rows", []))
    return [migrate_v2_to_v4(unified_genome_v2_from_dict(row.get("genome", row))) for row in rows]


def load_v3_execution(path: Path | None):
    if path is None or not path.exists():
        return BASELINE_EXECUTION_GENOME_V4
    payload = json.loads(path.read_text(encoding="utf-8"))
    return migrate_v3_execution_to_v4(execution_genome_v3_from_dict(payload.get("execution_genome", payload)))


def build(size: int, seed: int, macro_path: Path | None, execution_path: Path | None) -> list[dict]:
    if size < 4:
        raise ValueError("V4 population must contain at least four candidates")
    rng = random.Random(seed)
    v3_macros = load_v3_macros(macro_path)
    v3_execution = load_v3_execution(execution_path)
    mechanisms = list(MECHANISM_SEEDS_V4.values())
    rows = []
    counts = [size * 25 // 100, size * 25 // 100, size * 20 // 100]
    counts.append(size - sum(counts))
    for _ in range(counts[0]):
        macro = mutate_macro_genome_v4(rng.choice(v3_macros), rng, 0.12)
        execution = mutate_execution_genome_v4(v3_execution, rng, 0.12)
        source, island = "v3_migration", "A"
        rows.append((macro, execution, source, island))
    for index in range(counts[1]):
        macro = mutate_macro_genome_v4(mechanisms[index % len(mechanisms)], rng, 0.10)
        execution = mutate_execution_genome_v4(BASELINE_EXECUTION_GENOME_V4, rng, 0.18)
        rows.append((macro, execution, macro.mechanism_source, "B"))
    for _ in range(counts[2]):
        left, right = rng.sample(mechanisms, 2)
        macro = mutate_macro_genome_v4(crossover_macro_genome_v4(left, right, rng), rng, 0.12)
        execution = crossover_execution_genome_v4(v3_execution, random_execution_genome_v4(rng), rng)
        rows.append((macro, execution, "cross_mechanism", "C"))
    for _ in range(counts[3]):
        rows.append((random_macro_genome_v4(rng), random_execution_genome_v4(rng), "stratified_random", "D"))
    rng.shuffle(rows)
    return [
        {"candidate_id": f"g000_{index:04d}", "generation": 0,
         "source_island": island, "mechanism_source": source,
         "macro_genome": asdict(macro), "execution_genome": asdict(execution)}
        for index, (macro, execution, source, island) in enumerate(rows)
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=20)
    parser.add_argument("--seed", type=int, default=410000)
    parser.add_argument("--v3-macro-panels", type=Path)
    parser.add_argument("--v3-execution", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = build(args.size, args.seed, args.v3_macro_panels, args.v3_execution)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "population_schema": "v4_joint_population_v1", "generation": 0,
        "rows": rows,
    }, indent=2), encoding="utf-8")
    print(f"V4 population saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
