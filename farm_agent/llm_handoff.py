"""Audit a completed autonomous search before an external LLM may review it.

This module deliberately separates evidence validation from language-model
review.  A missing API configuration is a blocked handoff, never a reason to
quietly substitute the deterministic review used during offline collection.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


REQUIRED_ROUNDS = ("macro_r1", "macro_r2", "execution_r1", "execution_r2")


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _label_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def best_real_macro_incumbent(output_dir: Path) -> dict[str, Any] | None:
    """Return the best zero-error macro genome, never a surrogate prediction."""
    candidates: list[dict[str, Any]] = []
    for label_path in output_dir.rglob("macro_*_labels.jsonl"):
        for row in _label_rows(label_path):
            if int(row.get("agent_error_turns", 0)):
                continue
            if not isinstance(row.get("genome"), dict):
                continue
            score = float(row.get("final_score", row.get("score", float("-inf"))))
            candidates.append({
                "score": score,
                "genome": row["genome"],
                "genome_id": row.get("genome_id"),
                "source_arm": row.get("source_arm"),
                "label_file": str(label_path.resolve()),
            })
    return max(candidates, key=lambda item: item["score"], default=None)


def audit_completed_loop(output_dir: Path, *, expected_cycles: int) -> dict[str, Any]:
    """Return the three hard preconditions for post-search LLM intervention.

    Preconditions are: all requested cycles finished, every round is a
    zero-error real rollout with its declared number of labels, and the
    macro/execution artifacts belong to one phase-controller data domain with
    surrogate artifacts available for both search axes.
    """
    control_path = output_dir / "autonomous_state.json"
    failures: list[str] = []
    if not control_path.exists():
        return {
            "schema": "phase_controller_llm_handoff_v1",
            "passed": False,
            "failures": ["missing_autonomous_state"],
            "checks": {},
        }

    control = read_json(control_path)
    completed_loop = (
        control.get("status") == "completed"
        and int(control.get("next_cycle", 0)) >= expected_cycles
    )
    if not completed_loop:
        failures.append("requested_cycles_not_completed")

    round_records: list[dict[str, Any]] = []
    compiler_versions: set[str] = set()
    surrogate_artifacts: list[str] = []
    for cycle_index in range(expected_cycles):
        cycle_dir = output_dir / f"cycle_{cycle_index:03d}"
        state_path = cycle_dir / "cycle_state.json"
        if not state_path.exists():
            failures.append(f"missing_cycle_state:{cycle_index}")
            continue
        state = read_json(state_path)
        if state.get("status") != "completed":
            failures.append(f"cycle_not_completed:{cycle_index}")
        completed_rounds = set(state.get("completed_rounds", []))
        for round_name in REQUIRED_ROUNDS:
            result = state.get("round_results", {}).get(round_name, {})
            label_path = cycle_dir / f"{round_name}_labels.jsonl"
            rows = _label_rows(label_path) if label_path.exists() else []
            row_count = len(rows)
            declared_count = int(result.get("episode_count", 0))
            reported_error_turns = int(result.get("agent_error_turns", -1))
            label_error_turns = sum(int(row.get("agent_error_turns", 0)) for row in rows)
            valid = (
                round_name in completed_rounds
                and result.get("status") == "completed"
                and label_path.exists()
                and row_count == declared_count
                and reported_error_turns == 0
                and label_error_turns == 0
            )
            if not valid:
                failures.append(f"invalid_round:{cycle_index}:{round_name}")
            round_records.append({
                "cycle": cycle_index,
                "round": round_name,
                "rows": row_count,
                "declared_episodes": declared_count,
                "agent_error_turns": reported_error_turns,
                "label_agent_error_turns": label_error_turns,
                "max_score": result.get("metadata", {}).get("max_score"),
                "valid": valid,
            })
            if round_name.startswith("macro_") and label_path.exists():
                compiler_versions.update(
                    str(row.get("strategy_compiler_version", "missing"))
                    for row in _label_rows(label_path)
                )
        for artifact_name in ("macro_r2_surrogate.json", "execution_r1_surrogate.json"):
            artifact_path = cycle_dir / artifact_name
            if artifact_path.exists():
                surrogate_artifacts.append(str(artifact_path.resolve()))
            else:
                failures.append(f"missing_surrogate:{cycle_index}:{artifact_name}")

    compatible_domain = compiler_versions == {"compiler_v2_phase_controller"}
    if not compatible_domain:
        failures.append("mixed_or_missing_strategy_compiler_domain")

    checks = {
        "three_cycles_completed": completed_loop,
        "real_rollouts_zero_error_and_complete": not any(
            item.startswith("invalid_round:") for item in failures
        ),
        "phase_domain_and_surrogates_ready": compatible_domain and not any(
            item.startswith("missing_surrogate:") for item in failures
        ),
    }
    return {
        "schema": "phase_controller_llm_handoff_v1",
        "passed": not failures,
        "output_dir": str(output_dir.resolve()),
        "expected_cycles": expected_cycles,
        "control_status": control.get("status"),
        "checks": checks,
        "compiler_versions": sorted(compiler_versions),
        "surrogate_artifacts": surrogate_artifacts,
        "incumbent": best_real_macro_incumbent(output_dir),
        "rounds": round_records,
        "failures": failures,
    }
