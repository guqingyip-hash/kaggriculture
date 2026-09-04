"""Transparent execution-only V3.1 surrogate trained on real rollout labels.

It deliberately accepts only labels created with one fixed macro panel and the
V3.1 execution schema.  This prevents a macro-policy effect from being
mistaken for an execution-genome effect.
"""

from __future__ import annotations

from dataclasses import asdict
from itertools import combinations
from statistics import median
from typing import Any

import numpy as np

from .execution_genome import (
    CHAIN_MODES, INTERRUPT_POLICIES, TRANSPORT_CHAIN_MODES, WORKER_ROLE_MODES,
    E2_EXECUTION_GENOME, execution_genome_v3_from_dict,
)


SCHEDULER_FIELDS = tuple(asdict(E2_EXECUTION_GENOME))
FEATURE_NAMES = (
    *SCHEDULER_FIELDS,
    *(f"chain_mode={value}" for value in CHAIN_MODES),
    *(f"worker_role_mode={value}" for value in WORKER_ROLE_MODES),
    *(f"interrupt_policy={value}" for value in INTERRUPT_POLICIES),
    *(f"transport_chain_mode={value}" for value in TRANSPORT_CHAIN_MODES),
)


def features(genome_data: dict[str, Any]) -> np.ndarray:
    genome = execution_genome_v3_from_dict(genome_data)
    numeric = [float(getattr(genome.scheduler, name)) for name in SCHEDULER_FIELDS]
    one_hot = [
        *(1.0 if genome.chain_mode == value else 0.0 for value in CHAIN_MODES),
        *(1.0 if genome.worker_role_mode == value else 0.0 for value in WORKER_ROLE_MODES),
        *(1.0 if genome.interrupt_policy == value else 0.0 for value in INTERRUPT_POLICIES),
        *(1.0 if genome.transport_chain_mode == value else 0.0 for value in TRANSPORT_CHAIN_MODES),
    ]
    return np.array([*numeric, *one_hot], dtype=float)


def _scaled(rows: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    X = np.vstack([features(row["execution_genome"]) for row in rows])
    mean, std = X.mean(axis=0), X.std(axis=0)
    std[std == 0.0] = 1.0
    return (X - mean) / std, mean, std


def _ridge(X: np.ndarray, y: np.ndarray, ridge: float) -> np.ndarray:
    return np.linalg.solve(X.T @ X + ridge * np.eye(X.shape[1]), X.T @ y)


def _artifact(
    kind: str, mean: np.ndarray, std: np.ndarray, weights: np.ndarray, *, bias: float = 0.0,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "execution_schema_version": "execution_v3_1",
        "schema": list(FEATURE_NAMES),
        "feature_mean": mean.tolist(),
        "feature_std": std.tolist(),
        "weights": weights.tolist(),
        "bias": float(bias),
    }


def _regression(rows: list[dict[str, Any]]) -> dict[str, Any]:
    X, mean, std = _scaled(rows)
    y = np.array([float(row["final_score"]) for row in rows])
    # Scaling the features centres X but does not itself create an intercept.
    # Store the real score baseline separately so predictions remain in the
    # correct units instead of incorrectly centring near zero.
    bias = float(y.mean())
    return _artifact("ridge_final_score_regression", mean, std, _ridge(X, y - bias, 20.0), bias=bias)


def _classifier(rows: list[dict[str, Any]]) -> dict[str, Any]:
    X, mean, std = _scaled(rows)
    threshold = median(float(row["final_score"]) for row in rows)
    y = np.array([1.0 if float(row["final_score"]) >= threshold else 0.0 for row in rows])
    weights = np.zeros(X.shape[1])
    probability_mean = float(np.clip(y.mean(), 1e-4, 1.0 - 1e-4))
    bias = float(np.log(probability_mean / (1.0 - probability_mean)))
    for _ in range(300):
        probability = 1.0 / (1.0 + np.exp(-np.clip(X @ weights + bias, -30.0, 30.0)))
        weights -= 0.06 * ((X.T @ (probability - y)) / len(rows) + weights / len(rows))
        bias -= 0.06 * float((probability - y).mean())
    result = _artifact("logistic_above_median_classifier", mean, std, weights, bias=bias)
    result["threshold"] = float(threshold)
    return result


def _ranker(rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[tuple[str, str, int, int], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((str(row["macro_genome_hash"]), str(row["opponent"]), int(row["seed"]), int(row["seat"])), []).append(row)
    pairs: list[tuple[np.ndarray, float]] = []
    for group in groups.values():
        for first, second in combinations(group, 2):
            difference = float(first["final_score"]) - float(second["final_score"])
            if difference:
                pairs.append((features(first["execution_genome"]) - features(second["execution_genome"]), 1.0 if difference > 0 else -1.0))
    if not pairs:
        zero = np.zeros(len(FEATURE_NAMES))
        return _artifact("pairwise_ridge_ranker", zero, np.ones_like(zero), zero)
    X = np.vstack([pair[0] for pair in pairs])
    mean, std = X.mean(axis=0), X.std(axis=0)
    std[std == 0.0] = 1.0
    return _artifact("pairwise_ridge_ranker", mean, std, _ridge((X - mean) / std, np.array([pair[1] for pair in pairs]), 10.0))


def fit_bundle(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) < 20:
        raise ValueError("execution V3.1 surrogate needs at least 20 real rollout labels")
    if any(row.get("label_schema") != "execution_v3_rollout_v1" for row in rows):
        raise ValueError("execution V3.1 surrogate requires homogeneous rollout labels")
    if any(int(row.get("agent_error_turns", 0)) for row in rows):
        raise ValueError("execution V3.1 surrogate refuses Agent-error labels")
    if any(row.get("domain_key", {}).get("execution_schema") != "execution_v3" for row in rows):
        raise ValueError("execution V3.1 surrogate detected an incompatible execution domain")
    return {
        "execution_surrogate_schema": "execution_v3_1_real_rollout_bundle_v1",
        "label_count": len(rows),
        "label_semantics": "real fixed-macro rollout final scores only",
        "regression": _regression(rows),
        "classifier": _classifier(rows),
        "ranker": _ranker(rows),
    }


def predict(model: dict[str, Any], genome_data: dict[str, Any]) -> float:
    if tuple(model.get("schema", ())) != FEATURE_NAMES:
        raise ValueError("execution surrogate feature schema mismatch")
    x = features(genome_data)
    mean = np.array(model["feature_mean"])
    std = np.array(model["feature_std"])
    weights = np.array(model["weights"])
    result = float(((x - mean) / std) @ weights + float(model.get("bias", 0.0)))
    if model["kind"] == "logistic_above_median_classifier":
        return float(1.0 / (1.0 + np.exp(-np.clip(result, -30.0, 30.0))))
    return result
