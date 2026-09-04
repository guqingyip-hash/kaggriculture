"""Schema-isolated V4 regression, classification, ranking and uncertainty models."""

from __future__ import annotations

from itertools import combinations
import math
import random
from statistics import median
from typing import Any

import numpy as np


LABEL_SCHEMA = "joint_v4_rollout_v1"
IGNORED_PATH_SUFFIXES = (".mechanism_source", ".route_id", ".name")


def flatten(prefix: str, value: Any, target: dict[str, float | str]) -> None:
    if isinstance(value, dict):
        for key, nested in sorted(value.items()):
            flatten(f"{prefix}.{key}", nested, target)
    elif isinstance(value, (list, tuple)):
        for index, nested in enumerate(value):
            flatten(f"{prefix}[{index}]", nested, target)
    elif isinstance(value, bool):
        target[prefix] = float(value)
    elif isinstance(value, (int, float)) and math.isfinite(float(value)):
        target[prefix] = float(value)
    elif isinstance(value, str) and not prefix.endswith(IGNORED_PATH_SUFFIXES):
        target[prefix] = value


def values_for(macro: dict[str, Any], execution: dict[str, Any]) -> dict[str, float | str]:
    result: dict[str, float | str] = {}
    flatten("macro", macro, result)
    flatten("execution", execution, result)
    return result


def _examples(rows: list[dict[str, Any]]) -> list[tuple[dict[str, float | str], float, tuple[str, int, int]]]:
    result = []
    for row in rows:
        if row.get("label_schema") != LABEL_SCHEMA:
            raise ValueError("V4 surrogate refuses a non-V4 label")
        if int(row.get("agent_error_turns", 0)):
            raise ValueError("V4 surrogate refuses Agent-error labels")
        domain = row.get("domain_key", {})
        if domain.get("macro_schema") != "macro_v4" or domain.get("execution_schema") != "execution_v4":
            raise ValueError("V4 surrogate detected a mixed schema domain")
        result.append((
            values_for(row["macro_genome"], row["execution_genome"]), float(row["final_score"]),
            (str(row["opponent"]), int(row["seed"]), int(row["seat"])),
        ))
    return result


def _spec(examples):
    numeric = tuple(sorted({key for values, _score, _group in examples for key, value in values.items() if isinstance(value, float)}))
    categories = {
        key: tuple(sorted({str(values.get(key, "<missing>")) for values, _score, _group in examples}))
        for key in sorted({key for values, _score, _group in examples for key, value in values.items() if isinstance(value, str)})
    }
    return numeric, categories


def _encode(values, numeric, categories):
    output = [float(values.get(name, 0.0)) for name in numeric]
    for name, vocabulary in categories.items():
        current = str(values.get(name, "<missing>"))
        output.extend(1.0 if current == value else 0.0 for value in vocabulary)
    return np.asarray(output, dtype=float)


def _ridge(X: np.ndarray, y: np.ndarray, ridge: float = 20.0) -> tuple[np.ndarray, float]:
    bias = float(y.mean())
    weights = np.linalg.solve(X.T @ X + ridge * np.eye(X.shape[1]), X.T @ (y - bias))
    return weights, bias


def fit_bundle(rows: list[dict[str, Any]], *, ensemble_size: int = 20, seed: int = 420000) -> dict[str, Any]:
    if len(rows) < 20:
        raise ValueError("V4 surrogate requires at least 20 real labels")
    examples = _examples(rows)
    numeric, categories = _spec(examples)
    raw = np.vstack([_encode(values, numeric, categories) for values, _score, _group in examples])
    mean, std = raw.mean(axis=0), raw.std(axis=0)
    std[std < 1e-8] = 1.0
    X = (raw - mean) / std
    y = np.asarray([score for _values, score, _group in examples])
    regression_weights, regression_bias = _ridge(X, y)

    threshold = float(median(y))
    labels = (y >= threshold).astype(float)
    classifier_weights = np.zeros(X.shape[1])
    probability = float(np.clip(labels.mean(), 1e-4, 1 - 1e-4))
    classifier_bias = float(np.log(probability / (1 - probability)))
    for _ in range(300):
        predicted = 1 / (1 + np.exp(-np.clip(X @ classifier_weights + classifier_bias, -30, 30)))
        classifier_weights -= 0.06 * ((X.T @ (predicted - labels)) / len(labels) + classifier_weights / len(labels))
        classifier_bias -= 0.06 * float((predicted - labels).mean())

    by_group: dict[tuple[str, int, int], list[int]] = {}
    for index, (_values, _score, group) in enumerate(examples):
        by_group.setdefault(group, []).append(index)
    pairs = []
    for indices in by_group.values():
        for first, second in combinations(indices, 2):
            if y[first] != y[second]:
                pairs.append((X[first] - X[second], 1.0 if y[first] > y[second] else -1.0))
    if pairs:
        PX = np.vstack([row[0] for row in pairs]); py = np.asarray([row[1] for row in pairs])
        rank_weights, _ = _ridge(PX, py, 10.0)
    else:
        rank_weights = np.zeros(X.shape[1])

    rng = random.Random(seed)
    ensemble = []
    for _ in range(max(1, ensemble_size)):
        indices = np.asarray([rng.randrange(len(rows)) for _ in rows])
        weights, bias = _ridge(X[indices], y[indices])
        ensemble.append({"weights": weights.tolist(), "bias": bias})
    return {
        "surrogate_schema": "joint_v4_surrogate_bundle_v1", "label_count": len(rows),
        "numeric_names": list(numeric), "categorical_values": {key: list(value) for key, value in categories.items()},
        "mean": mean.tolist(), "std": std.tolist(),
        "regression": {"weights": regression_weights.tolist(), "bias": regression_bias},
        "classifier": {"weights": classifier_weights.tolist(), "bias": classifier_bias, "threshold": threshold},
        "ranker": {"weights": rank_weights.tolist()}, "uncertainty_ensemble": ensemble,
    }


def predict(bundle: dict[str, Any], macro: dict[str, Any], execution: dict[str, Any]) -> dict[str, float]:
    if bundle.get("surrogate_schema") != "joint_v4_surrogate_bundle_v1":
        raise ValueError("not a V4 surrogate bundle")
    raw = _encode(values_for(macro, execution), bundle["numeric_names"], bundle["categorical_values"])
    x = (raw - np.asarray(bundle["mean"])) / np.asarray(bundle["std"])
    regression = bundle["regression"]
    score = float(x @ np.asarray(regression["weights"]) + regression["bias"])
    classifier = bundle["classifier"]
    logit = float(x @ np.asarray(classifier["weights"]) + classifier["bias"])
    quality = float(1 / (1 + np.exp(-np.clip(logit, -30, 30))))
    ranking = float(x @ np.asarray(bundle["ranker"]["weights"]))
    ensemble = np.asarray([
        float(x @ np.asarray(model["weights"]) + model["bias"])
        for model in bundle["uncertainty_ensemble"]
    ])
    return {"score": score, "quality_probability": quality, "ranking": ranking,
            "uncertainty": float(ensemble.std())}
