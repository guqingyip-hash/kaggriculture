"""Generate a fixed-schema mixed-mechanism population for real rollouts."""

import argparse, json, random, sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from farm_agent.unified_genome import BASELINE_UNIFIED_GENOME, genome_dict, random_unified_genome

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=100)
    parser.add_argument("--seed", type=int, default=37000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.size < 2: parser.error("--size must be at least 2")
    rng, genomes = random.Random(args.seed), [BASELINE_UNIFIED_GENOME]
    while len(genomes) < args.size:
        candidate = random_unified_genome(rng)
        if candidate not in genomes: genomes.append(candidate)
    payload = {"created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
               "kind": "unified_policy_population", "seed": args.seed,
               "rows": [{"genome_id": i, "genome": genome_dict(genome)} for i, genome in enumerate(genomes)]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "count": len(genomes)}, indent=2))
if __name__ == "__main__": main()
