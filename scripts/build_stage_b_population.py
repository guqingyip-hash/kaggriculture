"""Build a diverse, evidence-based Stage B population from prior rollouts."""

import argparse, json
from collections import defaultdict
from pathlib import Path

def grouped(rows):
    groups = defaultdict(list)
    for row in rows: groups[int(row["genome_id"])].append(row)
    return groups

def mean_margin(rows): return sum(float(row["score_difference"]) for row in rows) / len(rows)

def load_jsonl(path): return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage_a_population", type=Path)
    parser.add_argument("stage_a_labels", type=Path)
    parser.add_argument("ea_generation", type=Path)
    parser.add_argument("validation_labels", type=Path)
    parser.add_argument("--per-arm", type=int, default=20)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    stage_a_population = {int(row["genome_id"]): row["genome"] for row in json.loads(args.stage_a_population.read_text(encoding="utf-8"))["rows"]}
    ea_population = {int(row["genome_id"]): row for row in json.loads(args.ea_generation.read_text(encoding="utf-8"))["rows"]}
    source_a = grouped(load_jsonl(args.stage_a_labels)); source_b = grouped(load_jsonl(args.validation_labels))
    best_a = sorted(source_a, key=lambda key: mean_margin(source_a[key]), reverse=True)[:args.per_arm]
    best_b = sorted(source_b, key=lambda key: mean_margin(source_b[key]), reverse=True)[:args.per_arm]
    # Counterexamples expose regions where the seed-39000 surrogate was confident but wrong.
    counterexamples = sorted(source_b, key=lambda key: (ea_population[key]["predicted_margin"], -mean_margin(source_b[key])), reverse=True)[:args.per_arm]
    rows, seen = [], set()
    for arm, ids, source in (("stage_a_winners", best_a, stage_a_population),
                             ("heldout_winners", best_b, ea_population),
                             ("surrogate_counterexamples", counterexamples, ea_population)):
        for genome_id in ids:
            genome = source[genome_id] if arm == "stage_a_winners" else source[genome_id]["genome"]
            key = json.dumps(genome, sort_keys=True)
            if key not in seen:
                seen.add(key); rows.append({"genome_id": len(rows), "source_arm": arm, "genome": genome})
    payload = {"kind": "stage_b_evidence_population", "rows": rows,
               "source_counts": {"stage_a_winners": len(best_a), "heldout_winners": len(best_b), "surrogate_counterexamples": len(counterexamples)}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "unique_candidates": len(rows), "source_counts": payload["source_counts"]}, indent=2))
if __name__ == "__main__": main()
