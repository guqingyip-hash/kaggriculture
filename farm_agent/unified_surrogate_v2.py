"""Transparent V2 surrogate models with a categorical executor encoding."""

from __future__ import annotations

from dataclasses import fields
from itertools import combinations
from typing import Any

import numpy as np

from .execution_profiles import EXECUTION_PROFILES
from .unified_genome_v2 import UnifiedPolicyGenomeV2


GENOME_FIELDS = tuple(field.name for field in fields(UnifiedPolicyGenomeV2))
PROFILE_FIELDS = tuple(f"executor={name}" for name in EXECUTION_PROFILES)
FEATURE_NAMES = tuple(name for name in GENOME_FIELDS if name != "executor_profile") + PROFILE_FIELDS


def features(genome: dict[str, Any]) -> np.ndarray:
    if set(genome) != set(GENOME_FIELDS):
        raise ValueError("unified V2 surrogate genome schema mismatch")
    profile = str(genome["executor_profile"])
    if profile not in EXECUTION_PROFILES:
        raise ValueError(f"unknown executor profile in label: {profile}")
    numeric = [float(genome[name]) for name in GENOME_FIELDS if name != "executor_profile"]
    one_hot = [1.0 if profile == name else 0.0 for name in EXECUTION_PROFILES]
    return np.array([*numeric, *one_hot], dtype=float)


def _scaled(rows: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    X = np.vstack([features(row["genome"]) for row in rows])
    mean, std = X.mean(axis=0), X.std(axis=0)
    std[std == 0.0] = 1.0
    return (X - mean) / std, mean, std


def _ridge(X: np.ndarray, y: np.ndarray, ridge: float) -> np.ndarray:
    return np.linalg.solve(X.T @ X + ridge * np.eye(X.shape[1]), X.T @ y)


def _artifact(kind: str, mean: np.ndarray, std: np.ndarray, weights: np.ndarray) -> dict[str, Any]:
    return {
        "kind": kind,
        "policy_schema_version": "unified_v2",
        "schema": list(FEATURE_NAMES),
        "feature_mean": mean.tolist(),
        "feature_std": std.tolist(),
        "weights": weights.tolist(),
    }


def fit_regression(rows: list[dict[str, Any]], ridge: float = 10.0) -> dict[str, Any]:
    X, mean, std = _scaled(rows)
    return _artifact(
        "ridge_margin_regression", mean, std,
        _ridge(X, np.array([float(row["score_difference"]) for row in rows]), ridge),
    )


def fit_classifier(rows: list[dict[str, Any]], ridge: float = 1.0, steps: int = 300) -> dict[str, Any]:
    X, mean, std = _scaled(rows)
    y = np.array([1.0 if row["outcome"] == "win" else 0.0 for row in rows])
    weights = np.zeros(X.shape[1])
    for _ in range(steps):
        probability = 1.0 / (1.0 + np.exp(-np.clip(X @ weights, -30.0, 30.0)))
        weights -= 0.08 * ((X.T @ (probability - y)) / len(rows) + ridge * weights / len(rows))
    return _artifact("logistic_win_classifier", mean, std, weights)


def fit_ranker(rows: list[dict[str, Any]], ridge: float = 10.0) -> dict[str, Any]:
    groups: dict[tuple[str, int, int], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((str(row["opponent"]), int(row["seed"]), int(row["seat"])), []).append(row)
    pairs: list[tuple[np.ndarray, float]] = []
    for group in groups.values():
        for first, second in combinations(group, 2):
            difference = float(first["score_difference"]) - float(second["score_difference"])
            if difference:
                pairs.append((features(first["genome"]) - features(second["genome"]), 1.0 if difference > 0 else -1.0))
    if not pairs:
        mean = np.zeros(len(FEATURE_NAMES))
        return _artifact("pairwise_ridge_ranker", mean, np.ones_like(mean), mean)
    X = np.vstack([pair[0] for pair in pairs])
    mean, std = X.mean(axis=0), X.std(axis=0)
    std[std == 0.0] = 1.0
    return _artifact("pairwise_ridge_ranker", mean, std, _ridge((X - mean) / std, np.array([pair[1] for pair in pairs]), ridge))


def predict(model: dict[str, Any], genome: dict[str, Any]) -> float:
    if tuple(model.get("schema", ())) != FEATURE_NAMES:
        raise ValueError("surrogate artifact does not match V2 feature schema")
    x = features(genome)
    mean, std, weights = (np.array(model["feature_mean"]), np.array(model["feature_std"]), np.array(model["weights"]))
    value = float(((x - mean) / std) @ weights)
    return float(1.0 / (1.0 + np.exp(-np.clip(value, -30.0, 30.0)))) if model["kind"] == "logistic_win_classifier" else value


def fit_bundle(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) < 2:
        raise ValueError("at least two real rollout labels are required")
    return {
        "policy_schema_version": "unified_v2",
        "label_count": len(rows),
        "label_semantics": "real_environment_rollouts_only",
        "regression": fit_regression(rows),
        "classifier": fit_classifier(rows),
        "ranker": fit_ranker(rows),
    }
