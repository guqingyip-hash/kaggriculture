"""Fit and evaluate own-cash regression, classification and ranking surrogates."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_own_score_surrogate import fit_bundle, predict


def split(rows: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    # policy_id is a content hash, so rows from different collection rounds
    # cannot leak across splits merely because their local genome_id matches.
    ordered = sorted(rows, key=lambda row: str(row.get("policy_id", row["genome_id"])))
    rng = np.random.default_rng(20260829)
    order = rng.permutation(len(ordered))
    train_end, validation_end = int(0.70 * len(ordered)), int(0.85 * len(ordered))
    return (
        [ordered[index] for index in order[:train_end]],
        [ordered[index] for index in order[train_end:validation_end]],
        [ordered[index] for index in order[validation_end:]],
    )


def evaluate(bundle: dict, rows: list[dict]) -> dict:
    actual = np.array([float(row["mean_score"]) for row in rows])
    predicted = np.array([predict(bundle["regression"], row["genome"]) for row in rows])
    mae = float(np.mean(np.abs(predicted - actual)))
    r2 = float(1.0 - np.sum((actual - predicted) ** 2) / np.sum((actual - actual.mean()) ** 2))
    threshold = float(bundle["high_value_threshold_mean_cash"])
    truth = actual >= threshold
    probability = np.array([predict(bundle["classifier"], row["genome"]) for row in rows])
    predicted_class = probability >= 0.5
    precision = float(np.sum(predicted_class & truth) / max(1, np.sum(predicted_class)))
    recall = float(np.sum(predicted_class & truth) / max(1, np.sum(truth)))

    rng = np.random.default_rng(20260830)
    pairs = rng.choice(len(rows), size=(min(20000, len(rows) * 10), 2), replace=True)
    correct = 0
    usable = 0
    for first, second in pairs:
        if actual[first] == actual[second]:
            continue
        delta = predict(bundle["ranker"], rows[first]["genome"]) - predict(bundle["ranker"], rows[second]["genome"])
        correct += int((delta > 0) == (actual[first] > actual[second]))
        usable += 1
    return {
        "genomes": len(rows),
        "regression_mae_cash": round(mae, 3),
        "regression_r2": round(r2, 4),
        "top_quartile_precision": round(precision, 4),
        "top_quartile_recall": round(recall, 4),
        "rank_pair_accuracy": round(correct / max(1, usable), 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.dataset.read_text(encoding="utf-8"))
    if payload.get("dataset_schema_version") != "compiled_v2_own_score_aggregate_v1":
        raise ValueError("expected compiled own-score aggregate dataset")
    train, validation, test = split(payload["rows"])
    bundle = fit_bundle(train)
    bundle["dataset"] = str(args.dataset.resolve())
    bundle["split"] = {"train": len(train), "validation": len(validation), "test": len(test), "seed": 20260829}
    bundle["metrics"] = {"validation": evaluate(bundle, validation), "test": evaluate(bundle, test)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "metrics": bundle["metrics"]}, indent=2))


if __name__ == "__main__":
    main()
