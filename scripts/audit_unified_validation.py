"""Audit whether a unified-policy surrogate transfers to an unseen seed."""

import argparse, json, math
from collections import defaultdict
from pathlib import Path
from statistics import mean

def correlation(first, second):
    if len(first) < 2: return None
    a, b = mean(first), mean(second)
    numerator = sum((x-a)*(y-b) for x, y in zip(first, second))
    left = math.sqrt(sum((x-a)**2 for x in first)); right = math.sqrt(sum((y-b)**2 for y in second))
    return None if not left or not right else round(numerator/(left*right), 4)

def summary(rows):
    margins = [row["mean_margin"] for row in rows]
    return {"genomes": len(rows), "mean_margin": round(mean(margins), 2),
            "positive_margin_rate": round(sum(value > 0 for value in margins)/len(rows), 4),
            "mean_win_rate": round(mean(row["win_rate"] for row in rows), 4)}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("generation", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    predicted = {int(row["genome_id"]): row for row in json.loads(args.generation.read_text(encoding="utf-8"))["rows"]}
    grouped = defaultdict(list)
    for line in args.labels.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line); grouped[int(row["genome_id"])].append(row)
    rows = []
    for genome_id, games in grouped.items():
        forecast = predicted[genome_id]
        margins = [float(game["score_difference"]) for game in games]
        rows.append({"genome_id": genome_id, "predicted_margin": forecast["predicted_margin"],
                     "predicted_win_probability": forecast["predicted_win_probability"],
                     "predicted_rank": forecast["predicted_rank"],
                     "mean_margin": round(mean(margins), 2),
                     "win_rate": sum(margin > 0 for margin in margins)/len(margins),
                     "games": len(games)})
    rows.sort(key=lambda row: row["genome_id"])
    actual = [row["mean_margin"] for row in rows]
    report = {"validated_genomes": len(rows), "games": sum(row["games"] for row in rows),
              "prediction_correlation": {"margin": correlation([row["predicted_margin"] for row in rows], actual),
                                         "win_probability": correlation([row["predicted_win_probability"] for row in rows], actual),
                                         "rank": correlation([row["predicted_rank"] for row in rows], actual)},
              "all": summary(rows),
              "by_predicted_top_k": {str(k): summary(sorted(rows, key=lambda row: row["predicted_margin"], reverse=True)[:k]) for k in (5, 10, 20, 50)},
              "best_actual": sorted(rows, key=lambda row: row["mean_margin"], reverse=True)[:10],
              "rows": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("validated_genomes", "games", "prediction_correlation", "all", "by_predicted_top_k", "best_actual")}, indent=2))
if __name__ == "__main__": main()
