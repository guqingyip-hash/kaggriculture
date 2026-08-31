"""Evidence-based global source allocation for the next ETO search round."""

from __future__ import annotations

from collections import defaultdict
from math import exp
from statistics import mean
from typing import Any


def source_evidence(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Summarise transfer arms using robust target-domain own-score labels."""
    if not rows:
        raise ValueError("at least one aggregate row is required")
    all_scores = [float(row["mean_score"]) for row in rows]
    threshold = sorted(all_scores)[int(0.75 * (len(all_scores) - 1))]
    by_arm: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_arm[str(row.get("source_arm", "unspecified"))].append(row)

    evidence = []
    for arm, group in by_arm.items():
        average = mean(float(row["mean_score"]) for row in group)
        robust = mean(float(row["risk_adjusted_score"]) for row in group)
        hit_rate = mean(float(row["mean_score"]) >= threshold for row in group)
        evidence.append({
            "source_arm": arm,
            "genomes": len(group),
            "mean_score": round(average, 3),
            "mean_risk_adjusted_score": round(robust, 3),
            "top_quartile_hit_rate": round(hit_rate, 4),
            "best_mean_score": round(max(float(row["mean_score"]) for row in group), 3),
        })
    return sorted(evidence, key=lambda row: row["mean_risk_adjusted_score"], reverse=True)


def allocation(
    evidence: list[dict[str, Any]], eligible_arms: set[str], minimum_share: float = 0.20,
) -> dict[str, float]:
    """Turn observed source success into a tempered sampling distribution.

    This is deliberately *global* allocation. It is not presented as a Town or
    opponent-aware gate because the current own-score corpus has no such labels.
    """
    eligible = [row for row in evidence if row["source_arm"] in eligible_arms]
    if not eligible:
        raise ValueError("no eligible source arms have evidence")
    centre = mean(float(row["mean_risk_adjusted_score"]) for row in eligible)
    scale = max(1.0, max(abs(float(row["mean_risk_adjusted_score"]) - centre) for row in eligible))
    if minimum_share < 0.0 or minimum_share * len(eligible) >= 1.0:
        raise ValueError("minimum_share must leave positive adaptive allocation mass")
    raw = {
        row["source_arm"]: exp((float(row["mean_risk_adjusted_score"]) - centre) / scale)
        for row in eligible
    }
    total = sum(raw.values())
    adaptive_mass = 1.0 - minimum_share * len(eligible)
    return {
        arm: minimum_share + adaptive_mass * value / total
        for arm, value in raw.items()
    }
