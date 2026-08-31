"""Explicit pause gate for a discovered high-scoring research candidate."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_DISCOVERY_SCORE = 120_000.0


def ensure_research_control(state: dict[str, Any]) -> dict[str, Any]:
    updated = deepcopy(state)
    control = updated.get("research_control")
    if not isinstance(control, dict):
        updated["research_control"] = {
            "status": "active",
            "candidate_discovery_score": DEFAULT_DISCOVERY_SCORE,
            "rule": "Pause after any zero-error rollout reaches the discovery score; require human review before resuming.",
        }
    return updated


def apply_candidate_stop_gate(
    state: dict[str, Any], *, report: dict[str, Any], report_path: Path,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Pause research on the first valid >= threshold own-score observation."""
    updated = ensure_research_control(state)
    control = updated["research_control"]
    threshold = float(control.get("candidate_discovery_score", DEFAULT_DISCOVERY_SCORE))
    valid = [
        row for row in report.get("records", [])
        if int(row.get("agent_error_turns", 0)) == 0 and "own_score" in row
    ]
    candidate = max(valid, key=lambda row: float(row["own_score"]), default=None)
    if candidate is None or float(candidate["own_score"]) < threshold:
        return updated, None
    event = {
        "event": "candidate_discovery_stop",
        "at": _timestamp(),
        "threshold": threshold,
        "own_score": float(candidate["own_score"]),
        "report_path": str(report_path.resolve()),
        "candidate": {
            key: candidate[key]
            for key in ("policy_id", "genome_id", "executor_profile", "profile", "opponent", "seed", "seat", "score_difference")
            if key in candidate
        },
        "next_action": "Human review required: verify multi-seed stability before any promotion or further autonomous search.",
    }
    control["status"] = "paused_candidate_found"
    control["stop_event"] = event
    updated["next_gate"] = "AUTOMATIC RESEARCH PAUSED: a >=120k candidate was found; await human review and explicit resume."
    return updated, event


def resume_research(state: dict[str, Any]) -> dict[str, Any]:
    updated = ensure_research_control(state)
    updated["research_control"]["status"] = "active"
    updated["research_control"]["resumed_at"] = _timestamp()
    updated["next_gate"] = "research resumed by human; continue from the current evidence-gated agenda"
    return updated


def is_paused(state: dict[str, Any]) -> bool:
    return ensure_research_control(state)["research_control"].get("status") != "active"


def _timestamp() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
