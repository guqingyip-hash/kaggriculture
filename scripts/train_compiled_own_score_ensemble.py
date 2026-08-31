"""Train a bootstrap regression ensemble for uncertainty-aware ETO screening."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.compiled_own_score_surrogate import (
    artifact, fit_bundle, predict_regression_ensemble, ridge, scaled, with_intercept,
)


def split(rows: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    ordered = sorted(rows, key=lambda row: str(row.get("policy_id", row["genome_id"])))
    rng = np.random.default_rng(20260829)
    order = rng.permutation(len(ordered))
    first, second = int(0.70 * len(ordered)), int(0.85 * len(ordered))
    return ([ordered[i] for i in order[:first]], [ordered[i] for i in order[first:second]], [ordered[i] for i in order[second:]])


def fit_member(rows: list[dict]) -> dict:
    x, feature_mean, feature_std = scaled(rows)
    target = np.log1p(np.array([float(row["mean_score"]) for row in rows]))
    return artifact("ridge_log1p_mean_cash", feature_mean, feature_std, ridge(with_intercept(x), target), has_intercept=True)


def evaluate(ensemble: list[dict], rows: list[dict]) -> dict:
    actual = np.array([float(row["mean_score"]) for row in rows])
    pairs = [predict_regression_ensemble(ensemble, row["genome"]) for row in rows]
    predicted = np.array([pair[0] for pair in pairs])
    uncertainty = np.array([pair[1] for pair in pairs])
    error = np.abs(predicted - actual)
    r2 = 1.0 - np.sum((actual - predicted) ** 2) / np.sum((actual - actual.mean()) ** 2)
    correlation = float(np.corrcoef(error, uncertainty)[0, 1]) if len(rows) > 1 else 0.0
    return {
        "genomes": len(rows),
        "mae_cash": round(float(error.mean()), 3),
        "r2": round(float(r2), 4),
        "error_uncertainty_correlation": round(correlation, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--members", type=int, default=20)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = json.loads(args.dataset.read_text(encoding="utf-8"))
    train, validation, test = split(payload["rows"])
    rng = np.random.default_rng(20260830)
    ensemble = []
    for _ in range(args.members):
        bootstrap = [train[index] for index in rng.integers(0, len(train), size=len(train))]
        ensemble.append(fit_member(bootstrap))
    result = {
        "dataset_schema_version": "compiled_v2_own_score_ensemble_v1",
        "dataset": str(args.dataset.resolve()),
        "members": args.members,
        "split": {"train": len(train), "validation": len(validation), "test": len(test), "seed": 20260829},
        "regression_ensemble": ensemble,
        "base_models": fit_bundle(train),
        "metrics": {"validation": evaluate(ensemble, validation), "test": evaluate(ensemble, test)},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "metrics": result["metrics"]}, indent=2))


if __name__ == "__main__":
    main()
