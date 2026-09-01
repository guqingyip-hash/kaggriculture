"""Run the mandatory post-three-cycle LLM review after evidence checks pass.

The script may wait for the offline experiment and for an ignored ``.env``
file.  It never falls back to a rules-only review: missing configuration is
recorded as ``waiting_for_llm_config`` or ``blocked_missing_llm_config``.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.llm_handoff import audit_completed_loop
from farm_agent.llm_genome_patch import (
    apply_llm_execution_patch,
    apply_llm_genome_patch,
    apply_llm_phase_patch,
    patch_contract,
    validate_experiment_budget_patch,
    validate_search_space_patch,
)
from farm_agent.research_agents import OpenAICompatibleJsonModel


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def _dotenv_values(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _llm_config(env_file: Path) -> dict[str, str]:
    dotenv = _dotenv_values(env_file)
    names = ("RESEARCH_LLM_BASE_URL", "RESEARCH_LLM_API_KEY", "RESEARCH_LLM_MODEL")
    return {name: os.environ.get(name) or dotenv.get(name, "") for name in names}


def _review_payload(
    audit: dict[str, Any],
    additional_evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {
        "audit_checks": audit["checks"],
        "compiler_versions": audit["compiler_versions"],
        "rounds": audit["rounds"],
        "incumbent": audit["incumbent"],
        "genome_patch_contract": patch_contract(),
        "instruction": (
            "Choose one falsifiable next high-level hypothesis and specify the matched control panel. "
            "You may recommend bounded genome or execution-plugin experiments, but may not claim a policy is promoted "
            "without new real rollout evidence."
        ),
    }
    if additional_evidence is not None:
        payload["additional_control_evidence"] = additional_evidence
    return payload


def _call_review(
    config: dict[str, str],
    audit: dict[str, Any],
    additional_evidence: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    model = OpenAICompatibleJsonModel(
        base_url=config["RESEARCH_LLM_BASE_URL"],
        api_key=config["RESEARCH_LLM_API_KEY"],
        model=config["RESEARCH_LLM_MODEL"],
    )
    result = model.complete_json(
        system=(
            "You are the mandatory post-cycle ReviewAgent for an evolutionary optimization experiment. "
            "Use only supplied real-rollout evidence. Return JSON containing `review` with: "
            "decision (continue, pause, or stop), primary_bottleneck (macro, execution, interaction, insufficient_evidence, or none), "
            "next_high_level_hypothesis, required_controls, evidence_summary, next_source_questions, and reason; plus "
            "a REQUIRED change_request object. It must choose exactly one change_layer: `macro`, `phase`, `execution`, or `search_space`. "
            "For macro/phase/execution, provide a `changes` object and leave search_space empty. For search_space, provide a "
            "search_space object with `mode` (expand or contract), `gene_groups`, and optional experiment_budget; leave changes empty. "
            "Never modify more than one of these four layers in one request. "
            "The supplied genome_patch_contract is absolute: respect every field and step bound. If evidence does not justify "
            "a direct parameter change, select search_space and return a bounded expand/contract request instead. "
            "Do not propose direct code edits or promote a surrogate-only candidate."
        ),
        task=(
            "Audit the completed phase-controller experiment together with any supplied matched-control evidence "
            "and define the next bounded experiment. Treat matched controls as stronger evidence than older small samples."
        ),
        payload=_review_payload(audit, additional_evidence),
    )
    review = result.get("review", result)
    required = ("decision", "primary_bottleneck", "next_high_level_hypothesis")
    missing = [key for key in required if not str(review.get(key, "")).strip()]
    if missing:
        raise ValueError("LLM review missing fields: " + ", ".join(missing))
    if "change_request" not in result and "genome_patch" not in result:
        raise ValueError("LLM review must contain a change_request")
    patch = result.get("change_request", result.get("genome_patch", {}))
    if not isinstance(patch, dict):
        raise ValueError("LLM change_request must be an object")
    layer = str(patch.get("change_layer", "macro"))
    if layer not in {"macro", "phase", "execution", "search_space"}:
        raise ValueError("LLM change_request must choose macro, phase, execution, or search_space")
    changes = patch.get("changes", {})
    search_space = patch.get("search_space", {})
    if not isinstance(changes, dict):
        raise ValueError("LLM change_request changes must be an object")
    if layer == "search_space":
        if changes:
            raise ValueError("search_space proposal cannot also change macro or execution fields")
        if not search_space:
            raise ValueError("search_space proposal must contain a bounded request")
        return review, {"change_layer": "search_space", "search_space": validate_search_space_patch(search_space)}
    if search_space:
        raise ValueError(f"{layer} proposal cannot also change search space")
    if not changes:
        raise ValueError(f"{layer} proposal must contain one or more bounded changes")
    incumbent = audit.get("incumbent")
    if not isinstance(incumbent, dict) or not isinstance(incumbent.get("genome"), dict):
        raise ValueError("LLM proposed a genome patch but no real incumbent is available")
    if layer == "macro":
        _, applied_patch = apply_llm_genome_patch(incumbent["genome"], changes)
    elif layer == "phase":
        _, applied_patch = apply_llm_phase_patch(incumbent["genome"], changes)
    else:
        _, applied_patch = apply_llm_execution_patch(incumbent["genome"], changes)
    return review, {
        **applied_patch,
        "change_layer": layer,
        "base_genome_id": incumbent.get("genome_id"),
        "base_score": incumbent.get("score"),
        "llm_hypothesis": str(patch.get("hypothesis", "")),
        "required_controls": patch.get("required_controls", []),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-dir", type=Path, required=True)
    parser.add_argument("--expected-cycles", type=int, default=3)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument(
        "--additional-evidence",
        type=Path,
        help="Optional JSON evidence from a completed matched-control experiment.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional path for the review artifact; defaults to <experiment-dir>/llm_handoff.json.",
    )
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--wait-for-llm-config", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=60)
    args = parser.parse_args()
    if args.expected_cycles < 1 or args.poll_seconds < 1:
        parser.error("expected-cycles and poll-seconds must be positive")

    output_path = args.output or args.experiment_dir / "llm_handoff.json"
    additional_evidence: dict[str, Any] | None = None
    if args.additional_evidence:
        try:
            loaded = json.loads(args.additional_evidence.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            parser.error(f"cannot read --additional-evidence: {exc}")
        if not isinstance(loaded, dict):
            parser.error("--additional-evidence must contain a JSON object")
        additional_evidence = {
            "path": str(args.additional_evidence),
            "data": loaded,
        }
    while True:
        audit = audit_completed_loop(args.experiment_dir, expected_cycles=args.expected_cycles)
        if not audit["passed"]:
            status = "waiting_for_experiment" if args.wait else "blocked_experiment_audit"
            _write_json(output_path, {"status": status, "updated_at": _now(), "audit": audit})
            if not args.wait:
                return 2
            time.sleep(args.poll_seconds)
            continue

        config = _llm_config(args.env_file)
        missing = [name for name, value in config.items() if not value]
        if missing:
            status = "waiting_for_llm_config" if args.wait_for_llm_config else "blocked_missing_llm_config"
            _write_json(output_path, {
                "status": status,
                "updated_at": _now(),
                "missing_configuration": missing,
                "audit": audit,
            })
            if not args.wait_for_llm_config:
                return 3
            time.sleep(args.poll_seconds)
            continue

        _write_json(output_path, {"status": "calling_llm", "updated_at": _now(), "audit": audit})
        try:
            review, genome_patch = _call_review(config, audit, additional_evidence)
        except Exception as exc:
            _write_json(output_path, {
                "status": "failed_llm_review",
                "updated_at": _now(),
                "error_type": type(exc).__name__,
                "error": str(exc),
                "audit": audit,
            })
            return 4
        _write_json(output_path, {
            "status": "completed_llm_review",
            "updated_at": _now(),
            "audit": audit,
            "review": review,
            "genome_patch": genome_patch,
            "additional_evidence": additional_evidence,
        })
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
