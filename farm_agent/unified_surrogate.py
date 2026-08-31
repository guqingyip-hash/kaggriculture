"""Small transparent regression, classification, and ranking surrogates."""

from __future__ import annotations

from dataclasses import asdict, fields
from itertools import combinations
from typing import Any

import numpy as np

from .unified_genome import UnifiedPolicyGenome

FEATURE_NAMES = tuple(field.name for field in fields(UnifiedPolicyGenome))


def features(genome: dict[str, Any]) -> np.ndarray:
    if set(genome) != set(FEATURE_NAMES):
        raise ValueError("unified surrogate genome schema mismatch")
    return np.array([float(genome[name]) for name in FEATURE_NAMES], dtype=float)


def _scaled(rows: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    X = np.vstack([features(row["genome"]) for row in rows])
    mean, std = X.mean(axis=0), X.std(axis=0)
    std[std == 0.0] = 1.0
    return (X - mean) / std, mean, std


def _ridge(X: np.ndarray, y: np.ndarray, ridge: float) -> np.ndarray:
    return np.linalg.solve(X.T @ X + ridge * np.eye(X.shape[1]), X.T @ y)


def _artifact(kind: str, mean: np.ndarray, std: np.ndarray, weights: np.ndarray) -> dict[str, Any]:
    return {"kind": kind, "schema": list(FEATURE_NAMES), "feature_mean": mean.tolist(),
            "feature_std": std.tolist(), "weights": weights.tolist()}


def fit_regression(rows: list[dict[str, Any]], ridge: float = 10.0) -> dict[str, Any]:
    X, mean, std = _scaled(rows)
    target = np.array([float(row["score_difference"]) for row in rows])
    return _artifact("ridge_margin_regression", mean, std, _ridge(X, target, ridge))


def fit_classifier(rows: list[dict[str, Any]], ridge: float = 1.0, steps: int = 300) -> dict[str, Any]:
    X, mean, std = _scaled(rows)
    y = np.array([1.0 if row["outcome"] == "win" else 0.0 for row in rows])
    weights = np.zeros(X.shape[1])
    for _ in range(steps):
        scores = np.clip(X @ weights, -30.0, 30.0)
        probability = 1.0 / (1.0 + np.exp(-scores))
        weights -= 0.08 * ((X.T @ (probability - y)) / len(rows) + ridge * weights / len(rows))
    return _artifact("logistic_win_classifier", mean, std, weights)


def fit_ranker(rows: list[dict[str, Any]], ridge: float = 10.0) -> dict[str, Any]:
    """Fit pairwise preferences only within the same opponent/seed/seat context."""
    groups: dict[tuple[str, int, int], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((str(row["opponent"]), int(row["seed"]), int(row["seat"])), []).append(row)
    pairs: list[tuple[np.ndarray, float]] = []
    for group in groups.values():
        for first, second in combinations(group, 2):
            margin = float(first["score_difference"]) - float(second["score_difference"])
            if margin:
                pairs.append((features(first["genome"]) - features(second["genome"]), 1.0 if margin > 0 else -1.0))
    if not pairs:
        # A valid zero model is preferable to pretending one-row data can rank.
        mean = np.zeros(len(FEATURE_NAMES))
        return _artifact("pairwise_ridge_ranker", mean, np.ones_like(mean), mean)
    X = np.vstack([pair[0] for pair in pairs])
    mean, std = X.mean(axis=0), X.std(axis=0)
    std[std == 0.0] = 1.0
    weights = _ridge((X - mean) / std, np.array([pair[1] for pair in pairs]), ridge)
    return _artifact("pairwise_ridge_ranker", mean, std, weights)


def predict(model: dict[str, Any], genome: dict[str, Any]) -> float:
    if tuple(model.get("schema", ())) != FEATURE_NAMES:
        raise ValueError("surrogate artifact schema does not match UnifiedPolicyGenome")
    x, mean, std, weights = features(genome), np.array(model["feature_mean"]), np.array(model["feature_std"]), np.array(model["weights"])
    value = float(((x - mean) / std) @ weights)
    if model["kind"] == "logistic_win_classifier":
        return float(1.0 / (1.0 + np.exp(-np.clip(value, -30.0, 30.0))))
    return value


def fit_bundle(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) < 2:
        raise ValueError("at least two real rollout labels are required")
    return {"schema": list(FEATURE_NAMES), "label_count": len(rows),
            "label_semantics": "real_environment_rollouts_only",
            "regression": fit_regression(rows), "classifier": fit_classifier(rows),
            "ranker": fit_ranker(rows)}
