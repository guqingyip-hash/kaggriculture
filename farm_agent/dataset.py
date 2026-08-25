"""Leakage-resistant dataset partitioning and candidate serialization."""

import hashlib
from dataclasses import asdict
from typing import Any

from .strategy import CandidatePlan


def stable_partition(key: str) -> str:
    bucket = int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16) % 10
    if bucket < 7:
        return "train"
    if bucket < 9:
        return "validation"
    return "test"


def partition_axes(
    *, seed: int, opponent: str, town_signature: str
) -> dict[str, str]:
    partitions = {
        "seed_partition": stable_partition(f"seed:{seed}"),
        "opponent_partition": stable_partition(f"opponent:{opponent}"),
        "town_partition": stable_partition(f"town:{town_signature}"),
    }
    values = set(partitions.values())
    strict = (
        "test" if "test" in values
        else "validation" if "validation" in values
        else "train"
    )
    partitions["strict_partition"] = strict
    return partitions


def serialize_candidate(plan: CandidatePlan) -> dict[str, Any]:
    return {
        "name": plan.name,
        "analytic_score": plan.analytic_score,
        "rollout_score": plan.rollout_score,
        "total_score": plan.total_score,
        "reasons": list(plan.reasons),
        "policy": asdict(plan.policy),
    }
