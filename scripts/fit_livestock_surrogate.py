"""Fit and audit an interpretable surrogate on real livestock rollouts.

The split is by genome id, never by daily row or individual episode.  Thus a
test genome has no rollout labels in training, which prevents the most obvious
policy-identity leakage in this first data set.
"""

import argparse
import json
import sys
from dataclasses import fields
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.livestock_search import LivestockGenome


FEATURES = tuple(field.name for field in fields(LivestockGenome))


def load_rows(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("no episode labels found")
    required = {"genome_id", "genome", "final_score", "score_difference", "agent_error_turns"}
    missing = required - set(rows[0])
    if missing:
        raise ValueError(f"episode labels missing fields: {sorted(missing)}")
    if any(int(row["agent_error_turns"]) for row in rows):
        raise ValueError("cannot fit on labels containing agent errors")
    return rows


def vector(genome: dict) -> np.ndarray:
    if set(genome) != set(FEATURES):
        raise ValueError("livestock genome schema mismatch")
    return np.array([float(genome[name]) for name in FEATURES], dtype=float)


def expanded_feature_names(degree: int) -> tuple[str, ...]:
    if degree == 1:
        return FEATURES
    if degree != 2:
        raise ValueError("degree must be 1 or 2")
    interactions = tuple(
        f"{FEATURES[first]}*{FEATURES[second]}"
        for first in range(len(FEATURES))
        for second in range(first, len(FEATURES))
    )
    return FEATURES + interactions


def expanded_vector(genome: dict, degree: int) -> np.ndarray:
    base = vector(genome)
    if degree == 1:
        return base
    if degree != 2:
        raise ValueError("degree must be 1 or 2")
    return np.concatenate((
        base,
        np.array([base[first] * base[second]
                  for first in range(len(base))
                  for second in range(first, len(base))], dtype=float),
    ))


def split_name(genome_id: int) -> str:
    remainder = genome_id % 10
    if remainder == 0:
        return "test"
    if remainder == 1:
        return "validation"
    return "train"


def fit_ridge(X: np.ndarray, y: np.ndarray, ridge_lambda: float) -> dict:
    mean, std = X.mean(axis=0), X.std(axis=0)
    std[std == 0] = 1.0
    scaled = (X - mean) / std
    design = np.column_stack((np.ones(len(scaled)), scaled))
    penalty = np.eye(design.shape[1]) * ridge_lambda
    penalty[0, 0] = 0.0  # Never penalize the intercept.
    weights = np.linalg.solve(design.T @ design + penalty, design.T @ y)
    return {"feature_mean": mean, "feature_std": std, "intercept": weights[0], "weights": weights[1:]}


def predict(model: dict, X: np.ndarray) -> np.ndarray:
    return model["intercept"] + ((X - model["feature_mean"]) / model["feature_std"]) @ model["weights"]


def rank(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="stable")
    result = np.empty(len(values), dtype=float)
    result[order] = np.arange(len(values), dtype=float)
    return result


def metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    error = actual - predicted
    rmse = float(np.sqrt(np.mean(error ** 2)))
    mae = float(np.mean(np.abs(error)))
    correlation = float(np.corrcoef(actual, predicted)[0, 1]) if len(actual) > 1 else 0.0
    spearman = float(np.corrcoef(rank(actual), rank(predicted))[0, 1]) if len(actual) > 1 else 0.0
    return {"count": int(len(actual)), "rmse": rmse, "mae": mae, "pearson": correlation, "spearman": spearman}


def aggregate(rows: list[dict], target: str) -> list[dict]:
    buckets: dict[int, list[dict]] = {}
    for row in rows:
        buckets.setdefault(int(row["genome_id"]), []).append(row)
    result = []
    for genome_id, games in sorted(buckets.items()):
        values = [float(game[target]) for game in games]
        result.append({
            "genome_id": genome_id,
            "genome": games[0]["genome"],
            "target": float(np.mean(values)),
            "games": len(games),
            "split": split_name(genome_id),
        })
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("episodes", type=Path)
    parser.add_argument("--target", choices=("final_score", "score_difference"), default="final_score")
    parser.add_argument("--ridge-lambda", type=float, default=10.0)
    parser.add_argument("--degree", type=int, choices=(1, 2), default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.ridge_lambda < 0:
        parser.error("--ridge-lambda must be non-negative")
    aggregate_rows = aggregate(load_rows(args.episodes), args.target)
    by_split = {name: [row for row in aggregate_rows if row["split"] == name] for name in ("train", "validation", "test")}
    if min(len(rows) for rows in by_split.values()) < 2:
        raise ValueError("each deterministic split needs at least two genomes")
    train_X = np.vstack([expanded_vector(row["genome"], args.degree) for row in by_split["train"]])
    train_y = np.array([row["target"] for row in by_split["train"]], dtype=float)
    model = fit_ridge(train_X, train_y, args.ridge_lambda)
    report = {
        "kind": "livestock_ridge_surrogate",
        "label_semantics": "mean_real_environment_episode_return_per_genome",
        "target": args.target,
        "features": list(expanded_feature_names(args.degree)),
        "degree": args.degree,
        "ridge_lambda": args.ridge_lambda,
        "split_rule": "genome_id % 10: 0=test, 1=validation, else=train",
        "environment_caveat": "only two seeds and two frozen opponents; this is not an unseen-environment claim",
        "model": {
            "feature_mean": model["feature_mean"].tolist(),
            "feature_std": model["feature_std"].tolist(),
            "intercept": float(model["intercept"]),
            "weights": model["weights"].tolist(),
        },
        "metrics": {},
        "predictions": {},
    }
    for name, rows in by_split.items():
        X = np.vstack([expanded_vector(row["genome"], args.degree) for row in rows])
        actual = np.array([row["target"] for row in rows], dtype=float)
        predicted = predict(model, X)
        report["metrics"][name] = metrics(actual, predicted)
        report["predictions"][name] = [
            {"genome_id": row["genome_id"], "actual": float(value), "predicted": float(pred)}
            for row, value, pred in zip(rows, actual, predicted)
        ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output.resolve()), "metrics": report["metrics"]}, indent=2))


if __name__ == "__main__":
    main()
