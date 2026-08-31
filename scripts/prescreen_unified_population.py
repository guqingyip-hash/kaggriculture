"""Use three trained surrogates to rank a large EA population before rollout."""

import argparse, json, sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from farm_agent.unified_surrogate import predict

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--top-k", type=int, default=20)
    parser.add_argument(
        "--rank-weight", type=float, default=0.0,
        help="pairwise-ranker contribution; keep 0 until held-out calibration is positive",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    population = json.loads(args.population.read_text(encoding="utf-8"))["rows"]
    model = json.loads(args.model.read_text(encoding="utf-8"))
    ranked = []
    for row in population:
        genome = row["genome"]
        margin = predict(model["regression"], genome)
        win_probability = predict(model["classifier"], genome)
        rank = predict(model["ranker"], genome)
        # The initial held-out audit found the ranker negatively correlated;
        # it stays disabled unless a later calibration justifies a nonzero weight.
        score = margin + 10_000.0 * (win_probability - 0.5) + args.rank_weight * rank
        ranked.append({**row, "predicted_margin": round(margin, 3),
                       "predicted_win_probability": round(win_probability, 5),
                       "predicted_rank": round(rank, 4), "surrogate_score": round(score, 3)})
    ranked.sort(key=lambda row: row["surrogate_score"], reverse=True)
    payload = {"kind": "surrogate_prescreen", "model": args.model.name,
               "candidate_count": len(ranked), "rows": ranked[:args.top_k]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "top": payload["rows"][:3]}, indent=2))
if __name__ == "__main__": main()
