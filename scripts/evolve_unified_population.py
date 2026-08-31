"""Create a surrogate-ranked EA generation from real rollout winners."""

import argparse, json, random, sys
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from farm_agent.unified_genome import crossover_unified_genome, mutate_unified_genome, unified_genome_from_dict, genome_dict
from farm_agent.unified_surrogate import predict

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--size", type=int, default=1000)
    parser.add_argument("--elite-count", type=int, default=50)
    parser.add_argument("--mutation-rate", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=39100)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    grouped = defaultdict(list)
    for line in args.labels.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line); grouped[int(row["genome_id"])].append(row)
    ranked = sorted(grouped.values(), key=lambda rows: sum(float(row["score_difference"]) for row in rows)/len(rows), reverse=True)
    elites = [unified_genome_from_dict(rows[0]["genome"]) for rows in ranked[:args.elite_count]]
    if len(elites) < 2: parser.error("need at least two labelled genomes")
    rng, population = random.Random(args.seed), list(elites)
    while len(population) < args.size:
        parent_a, parent_b = rng.choice(elites), rng.choice(elites)
        child = mutate_unified_genome(crossover_unified_genome(parent_a, parent_b, rng), rng, args.mutation_rate)
        population.append(child)
    model = json.loads(args.model.read_text(encoding="utf-8"))
    rows = []
    for genome in population:
        values = genome_dict(genome)
        margin = predict(model["regression"], values)
        win = predict(model["classifier"], values)
        rank = predict(model["ranker"], values)
        rows.append({"genome": values, "predicted_margin": round(margin, 3),
                     "predicted_win_probability": round(win, 5), "predicted_rank": round(rank, 5),
                     "surrogate_score": round(margin + 10000*(win-0.5) + 100*rank, 3)})
    rows.sort(key=lambda row: row["surrogate_score"], reverse=True)
    for index, row in enumerate(rows): row["genome_id"] = index
    payload = {"kind": "unified_ea_surrogate_generation", "parent_label_file": args.labels.name,
               "model": args.model.name, "size": args.size, "elite_count": args.elite_count,
               "mutation_rate": args.mutation_rate, "rows": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "top": rows[:3]}, indent=2))
if __name__ == "__main__": main()
