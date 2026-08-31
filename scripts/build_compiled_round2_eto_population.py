"""Create a broad V2 candidate population using verified own-score transfer priors."""

import argparse
import json
import random
import sys
from dataclasses import asdict, fields, replace
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_own_score_surrogate import predict
from farm_agent.eto_source_controller import allocation, source_evidence
from farm_agent.unified_genome_v2 import (
    UnifiedPolicyGenomeV2,
    random_unified_genome_v2,
    repair_unified_genome_v2,
    mutate_unified_genome_v2,
    unified_genome_v2_from_dict,
)


TRANSFER_ARMS = {"transferred_elite", "transferred_local_mutation"}


def crossover(first: UnifiedPolicyGenomeV2, second: UnifiedPolicyGenomeV2, rng: random.Random) -> UnifiedPolicyGenomeV2:
    values = {
        field.name: rng.choice((getattr(first, field.name), getattr(second, field.name)))
        for field in fields(UnifiedPolicyGenomeV2)
    }
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**values))


def weighted_choice(weights: dict[str, float], rng: random.Random) -> str:
    names, probabilities = zip(*weights.items())
    return rng.choices(names, weights=probabilities, k=1)[0]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("surrogate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate-count", type=int, default=10000)
    parser.add_argument("--selected-count", type=int, default=1500)
    parser.add_argument("--seed", type=int, default=44000)
    args = parser.parse_args()
    if args.candidate_count < args.selected_count or args.selected_count < 100:
        parser.error("candidate-count must be >= selected-count >= 100")

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    model = json.loads(args.surrogate.read_text(encoding="utf-8"))
    rows = dataset["rows"]
    evidence = source_evidence(rows)
    weights = allocation(evidence, TRANSFER_ARMS)
    rng = random.Random(args.seed)

    bank: dict[str, list[UnifiedPolicyGenomeV2]] = {}
    for arm in TRANSFER_ARMS:
        ranked = sorted(
            (row for row in rows if row.get("source_arm") == arm),
            key=lambda row: float(row["risk_adjusted_score"]), reverse=True,
        )[:100]
        bank[arm] = [unified_genome_v2_from_dict(row["genome"]) for row in ranked]
    if any(not genomes for genomes in bank.values()):
        raise ValueError("every transfer arm needs at least one historical genome")

    candidates: list[dict] = []
    seen: set[UnifiedPolicyGenomeV2] = set()
    local_target = int(args.candidate_count * 0.60)
    crossover_target = int(args.candidate_count * 0.25)

    def add(genome: UnifiedPolicyGenomeV2, arm: str) -> None:
        genome = replace(repair_unified_genome_v2(genome), executor_profile="E2_transport_chain")
        if genome in seen or len(candidates) >= args.candidate_count:
            return
        seen.add(genome)
        genome_dict = asdict(genome)
        candidates.append({
            "genome_id": len(candidates),
            "source_arm": arm,
            "genome": genome_dict,
            "predicted_mean_cash": predict(model["regression"], genome_dict),
            "predicted_top_quartile_probability": predict(model["classifier"], genome_dict),
        })

    while len(candidates) < local_target:
        arm = weighted_choice(weights, rng)
        rate = rng.choice((0.05, 0.08, 0.12, 0.18))
        add(mutate_unified_genome_v2(rng.choice(bank[arm]), rng, rate=rate), f"eto_local_{arm}")
    while len(candidates) < local_target + crossover_target:
        first_arm, second_arm = weighted_choice(weights, rng), weighted_choice(weights, rng)
        child = crossover(rng.choice(bank[first_arm]), rng.choice(bank[second_arm]), rng)
        add(mutate_unified_genome_v2(child, rng, rate=rng.choice((0.03, 0.06, 0.10))), "eto_cross_source")
    while len(candidates) < args.candidate_count:
        add(random_unified_genome_v2(rng), "target_random_exploration")

    ranked_by_cash = sorted(candidates, key=lambda row: row["predicted_mean_cash"], reverse=True)
    ranked_by_class = sorted(candidates, key=lambda row: row["predicted_top_quartile_probability"], reverse=True)
    selected: list[dict] = []
    used: set[int] = set()

    def take(pool: list[dict], count: int) -> None:
        for row in pool:
            if row["genome_id"] not in used and len(selected) < args.selected_count and count > 0:
                selected.append(row)
                used.add(row["genome_id"])
                count -= 1

    take(ranked_by_cash, int(args.selected_count * 0.65))
    take(ranked_by_class, int(args.selected_count * 0.15))
    random_quota = int(args.selected_count * 0.20)
    random_already_selected = sum(
        row["source_arm"] == "target_random_exploration" for row in selected
    )
    random_pool = [
        row for row in candidates
        if row["source_arm"] == "target_random_exploration" and row["genome_id"] not in used
    ]
    rng.shuffle(random_pool)
    take(random_pool, max(0, random_quota - random_already_selected))
    remaining = [row for row in candidates if row["genome_id"] not in used]
    rng.shuffle(remaining)
    take(remaining, args.selected_count - len(selected))
    for genome_id, row in enumerate(selected):
        row["genome_id"] = genome_id

    payload = {
        "kind": "compiled_v2_round2_eto_population",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "seed": args.seed,
        "candidate_count": len(candidates),
        "selected_count": len(selected),
        "selection": {"regression_top": "65%", "classifier_top": "15%", "random_reserve": "20%"},
        "fixed_executor": "E2_transport_chain",
        "source_evidence": evidence,
        "source_sampling_weights": weights,
        "rows": selected,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "selected": len(selected), "weights": weights}, indent=2))


if __name__ == "__main__":
    main()
