"""Observational Stage-A gene attribution; never claims causality."""

import argparse, json, math
from collections import defaultdict
from pathlib import Path
from statistics import mean

ANIMAL_COST = {"target_geese": 300, "target_cows": 400, "target_sheep": 500}

def correlation(first, second):
    a, b = mean(first), mean(second)
    numerator = sum((x-a)*(y-b) for x, y in zip(first, second))
    left = math.sqrt(sum((x-a)**2 for x in first)); right = math.sqrt(sum((y-b)**2 for y in second))
    return 0.0 if not left or not right else round(numerator/(left*right), 4)

def main():
    parser = argparse.ArgumentParser(); parser.add_argument("labels", type=Path); parser.add_argument("--output", type=Path, required=True); args = parser.parse_args()
    grouped = defaultdict(list)
    for line in args.labels.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line); grouped[int(row["genome_id"])].append(row)
    rows = [{"genome": games[0]["genome"], "mean_margin": mean(float(game["score_difference"]) for game in games),
             "win_rate": mean(float(game["outcome"] == "win") for game in games)} for games in grouped.values()]
    keys = rows[0]["genome"].keys()
    numeric, boolean = [], []
    for key in keys:
        values = [row["genome"][key] for row in rows]
        if isinstance(values[0], bool):
            on = [row["mean_margin"] for row in rows if row["genome"][key]]; off = [row["mean_margin"] for row in rows if not row["genome"][key]]
            boolean.append({"gene": key, "enabled_count": len(on), "disabled_count": len(off),
                            "enabled_mean_margin": round(mean(on),2), "disabled_mean_margin": round(mean(off),2),
                            "difference_enabled_minus_disabled": round(mean(on)-mean(off),2)})
        else:
            numeric.append({"gene": key, "margin_pearson": correlation([float(value) for value in values], [row["mean_margin"] for row in rows]),
                            "win_rate_pearson": correlation([float(value) for value in values], [row["win_rate"] for row in rows])})
    for row in rows:
        genome = row["genome"]
        livestock = sum(int(genome[key])*cost for key, cost in ANIMAL_COST.items())
        feed = (int(genome["target_cows"])+int(genome["target_sheep"])) * int(genome["feed_reserve_days"]) * 25
        land = 1000 if int(genome["target_quadrants"]) > 1 and int(genome["land_purchase_start_day"]) == 0 else 0
        row["opening_commitment"] = livestock + feed + land
    report = {"kind": "observational_gene_attribution_not_causal", "genomes": len(rows),
              "numeric_by_absolute_margin_correlation": sorted(numeric, key=lambda row: abs(row["margin_pearson"]), reverse=True),
              "boolean_by_margin_difference": sorted(boolean, key=lambda row: abs(row["difference_enabled_minus_disabled"]), reverse=True),
              "derived_opening_commitment": {"margin_pearson": correlation([row["opening_commitment"] for row in rows], [row["mean_margin"] for row in rows]),
                                             "best_10_mean": round(mean(sorted(rows, key=lambda row: row["mean_margin"], reverse=True)[:10][i]["opening_commitment"] for i in range(10)),2),
                                             "all_mean": round(mean(row["opening_commitment"] for row in rows),2)},
              "caveat": "one opponent and one seed; associations are only hypothesis generators"}
    args.output.parent.mkdir(parents=True, exist_ok=True); args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
if __name__ == "__main__": main()
