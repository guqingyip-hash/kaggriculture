"""Generate explicit ETO source-prior arms for a matched transfer probe.

Each arm encodes a documented prior, not an assertion that it will help.  The
collector evaluates every genome under the same target environment; transfer
gain is judged only after matched rollout comparison with target-only controls.
"""

import argparse
import json
import random
import sys
from dataclasses import asdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.livestock_search import (
    LivestockGenome,
    random_livestock_genome,
    repair_livestock_genome,
)


ARM_DESCRIPTIONS = {
    "target_only": "Target-domain control: uniformly sampled repaired genome with no transferred source prior.",
    "kimi_herd": "Kimi mixed COW/SHEEP annuity prior: larger herd, later purchase, three-day feed reserve.",
    "global_task_proven": "Current target-task evidence: modest herd, early purchase, low reserve, global task execution.",
    "crop_capital": "Transferred high-value crop capital prior: more MELON, modest herd, restrained expansion.",
    "cashflow_safe": "Cashflow protection prior: lower daily labour and later land with stronger operating reserve.",
}


def sample_arm(arm: str, rng: random.Random) -> LivestockGenome:
    if arm == "target_only":
        values = random_livestock_genome(rng)
    elif arm == "kimi_herd":
        values = LivestockGenome(rng.randint(6, 10), rng.randint(6, 12), rng.randint(9, 12), rng.randint(10, 13), rng.randrange(500, 1201, 100), 3, rng.randint(2, 5), rng.randint(7, 11), rng.randint(8, 14), 3)
    elif arm == "global_task_proven":
        values = LivestockGenome(rng.randint(3, 6), rng.randint(3, 6), rng.randint(6, 8), rng.randint(8, 11), rng.randrange(400, 901, 100), 3, rng.randint(3, 6), rng.randint(9, 14), rng.randint(6, 11), rng.randint(2, 3))
    elif arm == "crop_capital":
        values = LivestockGenome(rng.randint(3, 5), rng.randint(3, 6), rng.randint(7, 10), rng.randint(8, 11), rng.randrange(800, 1601, 100), 2, rng.randint(5, 9), rng.randint(6, 10), rng.randint(14, 20), rng.randint(2, 3))
    elif arm == "cashflow_safe":
        values = LivestockGenome(rng.randint(3, 7), rng.randint(3, 7), rng.randint(8, 12), rng.randint(7, 9), rng.randrange(1500, 2601, 100), 2, rng.randint(7, 11), rng.randint(8, 13), rng.randint(5, 10), rng.randint(3, 5))
    else:
        raise ValueError(f"unknown source arm: {arm}")
    return repair_livestock_genome(values)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-arm", type=int, default=25)
    parser.add_argument("--seed", type=int, default=33100)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.per_arm < 2:
        parser.error("--per-arm must be at least 2")
    rng = random.Random(args.seed)
    rows, used = [], set()
    for arm in ARM_DESCRIPTIONS:
        generated = 0
        while generated < args.per_arm:
            genome = sample_arm(arm, rng)
            key = (arm, genome)
            if key in used:
                continue
            used.add(key)
            rows.append({"genome_id": len(rows), "source_arm": arm, "genome": asdict(genome)})
            generated += 1
    payload = {"schema_version": 1, "kind": "eto_transfer_probe_population", "seed": args.seed, "arms": ARM_DESCRIPTIONS, "rows": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Generated {len(rows)} transfer-probe genomes: {args.output.resolve()}")


if __name__ == "__main__":
    main()
