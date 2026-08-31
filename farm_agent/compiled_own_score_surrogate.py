"""Small, transparent surrogates for compiled-strategy own-cash optimisation."""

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
        raise ValueError("compiled own-score surrogate genome schema mismatch")
    profile = str(genome["executor_profile"])
    if profile not in EXECUTION_PROFILES:
        raise ValueError(f"unknown executor profile: {profile}")
    numeric = [float(genome[name]) for name in GENOME_FIELDS if name != "executor_profile"]
    one_hot = [1.0 if profile == name else 0.0 for name in EXECUTION_PROFILES]
    return np.array([*numeric, *one_hot], dtype=float)


def scaled(rows: list[dict[str, Any]], mean: np.ndarray | None = None, std: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = np.vstack([features(row["genome"]) for row in rows])
    if mean is None or std is None:
        mean, std = x.mean(axis=0), x.std(axis=0)
        std[std == 0.0] = 1.0
    return (x - mean) / std, mean, std


def ridge(x: np.ndarray, y: np.ndarray, strength: float = 10.0) -> np.ndarray:
    return np.linalg.solve(x.T @ x + strength * np.eye(x.shape[1]), x.T @ y)


def logistic(x: np.ndarray, y: np.ndarray, strength: float = 1.0, steps: int = 500) -> np.ndarray:
    weights = np.zeros(x.shape[1])
    for _ in range(steps):
        probability = 1.0 / (1.0 + np.exp(-np.clip(x @ weights, -30.0, 30.0)))
        weights -= 0.08 * ((x.T @ (probability - y)) / len(x) + strength * weights / len(x))
    return weights


def with_intercept(x: np.ndarray) -> np.ndarray:
    """Add a learned baseline so zero-scaled features need not mean zero cash."""
    return np.column_stack([np.ones(len(x)), x])


def artifact(kind: str, mean: np.ndarray, std: np.ndarray, weights: np.ndarray, **metadata: Any) -> dict[str, Any]:
    return {
        "kind": kind,
        "policy_schema_version": "compiled_v2_own_score",
        "schema": list(FEATURE_NAMES),
        "feature_mean": mean.tolist(),
        "feature_std": std.tolist(),
        "weights": weights.tolist(),
        **metadata,
    }


def fit_bundle(train: list[dict[str, Any]], pair_limit: int = 50000) -> dict[str, Any]:
    x, mean, std = scaled(train)
    cash = np.array([float(row["mean_score"]) for row in train])
    log_cash = np.log1p(cash)
    threshold = float(np.quantile(cash, 0.75))
    high_value = (cash >= threshold).astype(float)

    pair_indices = list(combinations(range(len(train)), 2))
    rng = np.random.default_rng(20260829)
    if len(pair_indices) > pair_limit:
        pair_indices = [pair_indices[index] for index in rng.choice(len(pair_indices), pair_limit, replace=False)]
    pair_x, pair_y = [], []
    for first, second in pair_indices:
        direction = np.sign(cash[first] - cash[second])
        if direction:
            pair_x.append(x[first] - x[second])
            pair_y.append(direction)
    if pair_x:
        rank_x = np.vstack(pair_x)
        rank_mean, rank_std = rank_x.mean(axis=0), rank_x.std(axis=0)
        rank_std[rank_std == 0.0] = 1.0
        ranker = artifact("pairwise_ridge_ranker", rank_mean, rank_std, ridge((rank_x - rank_mean) / rank_std, np.array(pair_y)), pair_count=len(pair_y))
    else:
        ranker = artifact("pairwise_ridge_ranker", np.zeros(len(FEATURE_NAMES)), np.ones(len(FEATURE_NAMES)), np.zeros(len(FEATURE_NAMES)), pair_count=0)

    return {
        "dataset_schema_version": "compiled_v2_own_score_surrogate_v1",
        "train_genomes": len(train),
        "high_value_threshold_mean_cash": threshold,
        "regression": artifact("ridge_log1p_mean_cash", mean, std, ridge(with_intercept(x), log_cash), has_intercept=True),
        "classifier": artifact("logistic_top_quartile_mean_cash", mean, std, logistic(with_intercept(x), high_value), has_intercept=True, positive_rate=float(high_value.mean())),
        "ranker": ranker,
    }


def predict(model: dict[str, Any], genome: dict[str, Any]) -> float:
    if tuple(model.get("schema", ())) != FEATURE_NAMES:
        raise ValueError("surrogate schema mismatch")
    x = features(genome)
    scaled_x = (x - np.array(model["feature_mean"])) / np.array(model["feature_std"])
    if model.get("has_intercept", False):
        scaled_x = np.concatenate(([1.0], scaled_x))
    value = float(scaled_x @ np.array(model["weights"]))
    if model["kind"] == "ridge_log1p_mean_cash":
        return float(np.expm1(value))
    if model["kind"] == "logistic_top_quartile_mean_cash":
        return float(1.0 / (1.0 + np.exp(-np.clip(value, -30.0, 30.0))))
    return value


def predict_regression_ensemble(ensemble: list[dict[str, Any]], genome: dict[str, Any]) -> tuple[float, float]:
    """Return bootstrap mean and standard deviation of predicted cash."""
    if not ensemble:
        raise ValueError("regression ensemble cannot be empty")
    values = np.array([predict(model, genome) for model in ensemble])
    return float(values.mean()), float(values.std(ddof=0))
