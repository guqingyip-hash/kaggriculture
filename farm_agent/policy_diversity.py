"""Offline diversity diagnostics for versioned policy populations.

The metrics here are deliberately descriptive.  A different genome can still
compile to the same route, while two equal route signatures can behave
differently after market and execution feedback.  Neither result is used to
discard a candidate automatically.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import hashlib
import json
import math
import random
from typing import Any

from .strategy_compiler import compile_strategy
from .unified_genome_v2 import (
    UnifiedPolicyGenomeV2,
    genome_dict_v2,
    unified_genome_v2_from_dict,
)


def canonical_genome_hash(values: dict[str, Any]) -> str:
    """Stable hash of a repaired genome representation."""
    genome = unified_genome_v2_from_dict(values)
    payload = json.dumps(genome_dict_v2(genome), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def route_signature(genome: UnifiedPolicyGenomeV2) -> str:
    """A coarse compiled-route proxy, not a realized-behaviour signature."""
    strategy = compile_strategy(genome, executor_id=genome.executor_profile)
    stages = []
    for stage in strategy.stages:
        policy = stage.policy
        stages.append({
            "name": stage.name,
            "days": (stage.min_day, stage.max_day),
            "crops": tuple(sorted((plan.crop, plan.target_plots, plan.last_planting_day) for plan in policy.crops)),
            "animals": tuple(sorted((plan.animal, plan.target_count, plan.earliest_purchase_day, plan.last_purchase_day) for plan in policy.animals)),
            "land": (policy.land.target_quadrants, policy.land.earliest_purchase_day, policy.land.last_purchase_day),
            "liquidate": policy.selling.liquidate_from_day,
        })
    return hashlib.sha256(json.dumps(stages, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _entropy(values: list[Any]) -> float:
    counts = Counter(values)
    total = len(values)
    if total <= 1 or len(counts) <= 1:
        return 0.0
    raw = -sum((count / total) * math.log(count / total) for count in counts.values())
    return round(raw / math.log(len(counts)), 4)


def _field_entropy(rows: list[dict[str, Any]]) -> dict[str, float]:
    result: dict[str, float] = {}
    for field in rows[0]:
        values = [row[field] for row in rows]
        numeric = all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values)
        if numeric and len(set(values)) > 12:
            low, high = min(values), max(values)
            if high > low:
                values = [min(9, int(10 * (value - low) / (high - low))) for value in values]
        result[field] = _entropy(values)
    return result


def _sampled_distance(rows: list[dict[str, Any]], *, sample_pairs: int = 20000) -> dict[str, float | int]:
    """Estimate normalized mixed-field distance without a dense N^2 matrix."""
    fields = list(rows[0])
    numeric = [field for field in fields if all(isinstance(row[field], (int, float)) and not isinstance(row[field], bool) for row in rows)]
    ranges = {field: max(1e-9, max(row[field] for row in rows) - min(row[field] for row in rows)) for field in numeric}
    rng = random.Random(20260830)
    distances = []
    for _ in range(min(sample_pairs, max(0, len(rows) * (len(rows) - 1) // 2))):
        left, right = rng.sample(rows, 2)
        components = []
        for field in fields:
            if field in ranges:
                components.append(abs(float(left[field]) - float(right[field])) / ranges[field])
            else:
                components.append(0.0 if left[field] == right[field] else 1.0)
        distances.append(math.sqrt(sum(value * value for value in components) / len(components)))
    if not distances:
        return {"sample_pairs": 0, "mean": 0.0, "p10": 0.0, "near_duplicate_rate_under_0_05": 0.0}
    distances.sort()
    return {
        "sample_pairs": len(distances),
        "mean": round(sum(distances) / len(distances), 4),
        "p10": round(distances[max(0, int(0.10 * (len(distances) - 1)))], 4),
        "near_duplicate_rate_under_0_05": round(sum(value < 0.05 for value in distances) / len(distances), 4),
    }


def audit_population_diversity(genome_values: list[dict[str, Any]]) -> dict[str, Any]:
    if not genome_values:
        raise ValueError("population is empty")
    genomes = [unified_genome_v2_from_dict(values) for values in genome_values]
    rows = [genome_dict_v2(genome) for genome in genomes]
    hashes = [canonical_genome_hash(row) for row in rows]
    routes = [route_signature(genome) for genome in genomes]
    hash_counts, route_counts = Counter(hashes), Counter(routes)
    entropy = _field_entropy(rows)
    return {
        "kind": "policy_population_diversity_v1",
        "population_size": len(rows),
        "unique_genomes": len(hash_counts),
        "exact_duplicate_rows": len(rows) - len(hash_counts),
        "unique_compiled_route_signatures": len(route_counts),
        "duplicate_compiled_route_rows": len(rows) - len(route_counts),
        "field_entropy_normalized": entropy,
        "low_entropy_fields_under_0_10": sorted(field for field, value in entropy.items() if value < 0.10),
        "sampled_genome_distance": _sampled_distance(rows),
        "largest_route_signature_clusters": [
            {"signature": signature, "count": count}
            for signature, count in route_counts.most_common(10)
        ],
        "interpretation": {
            "genome": "Exact hashes and mixed-field distance describe parameter diversity only.",
            "route": "Compiled signatures describe macro-route diversity only; they are not replay behaviour.",
            "action": "Use this report to adjust generation quotas, never as an automatic fitness penalty without validation.",
        },
    }
