"""Offline ridge surrogate for constrained policy-genome rollouts.

The model is intentionally small and transparent.  It must be trained only on
rows that contain a real environment-derived ``realized_fitness``; proxy
fitness is never accepted as a label.
"""

from dataclasses import fields
from typing import Any

import numpy as np

from farm_agent.policy_search import PolicyGenome

FEATURE_NAMES = tuple(field.name for field in fields(PolicyGenome))


def feature_vector(genome: dict[str, Any]) -> np.ndarray:
    if set(genome) != set(FEATURE_NAMES):
        missing = set(FEATURE_NAMES) - set(genome)
        extra = set(genome) - set(FEATURE_NAMES)
        raise ValueError(f"genome schema mismatch: missing={sorted(missing)} extra={sorted(extra)}")
    values = np.array([float(genome[name]) for name in FEATURE_NAMES], dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("genome has non-finite feature values")
    return values


def fit_ridge(rows: list[dict[str, Any]], ridge_lambda: float = 10.0) -> dict[str, Any]:
    """Fit on real rollout labels and return a JSON-serializable artifact."""
    if len(rows) < 2:
        raise ValueError("at least two real rollout labels are required")
    if ridge_lambda < 0:
        raise ValueError("ridge_lambda must be non-negative")
    try:
        X = np.vstack([feature_vector(row["genome"]) for row in rows])
        y = np.array([float(row["realized_fitness"]) for row in rows], dtype=float)
    except KeyError as exc:
        raise ValueError("each label row needs genome and realized_fitness") from exc
    if not np.isfinite(y).all():
        raise ValueError("realized_fitness must be finite")
    mean = X.mean(axis=0)
    std = X.std(axis=0)
    std[std == 0.0] = 1.0
    scaled = (X - mean) / std
    weights = np.linalg.solve(
        scaled.T @ scaled + ridge_lambda * np.eye(scaled.shape[1]),
        scaled.T @ y,
    )
    return {
        "kind": "ridge_policy_surrogate",
        "schema": list(FEATURE_NAMES),
        "ridge_lambda": float(ridge_lambda),
        "feature_mean": mean.tolist(),
        "feature_std": std.tolist(),
        "weights": weights.tolist(),
        "label_count": len(rows),
        "label_semantics": "real_environment_rollout_fitness_only",
    }


def predict(model: dict[str, Any], genome: dict[str, Any]) -> float:
    if tuple(model.get("schema", ())) != FEATURE_NAMES:
        raise ValueError("surrogate schema does not match current PolicyGenome")
    x = feature_vector(genome)
    mean = np.array(model["feature_mean"], dtype=float)
    std = np.array(model["feature_std"], dtype=float)
    weights = np.array(model["weights"], dtype=float)
    if any(array.shape != x.shape for array in (mean, std, weights)):
        raise ValueError("surrogate artifact has incompatible vector sizes")
    if not np.isfinite(np.concatenate((mean, std, weights))).all() or (std == 0).any():
        raise ValueError("surrogate artifact is non-finite or invalid")
    return float(((x - mean) / std) @ weights)
