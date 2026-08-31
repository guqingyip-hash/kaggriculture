"""Run resumable outer cycles around the four-island two-loop experiment.

The competition submission is never edited by this controller. Each outer
cycle runs Macro R1/R2 and Execution R1/R2, then carries the previous cycle's
real Macro R2 labels into the next cycle's transfer island. An
OpenAI-compatible model is used only for bounded review when explicitly
requested and configured through environment variables.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.dual_loop_orchestrator import (
    CycleBudget,
    CycleManifest,
    CycleState,
    LLMReviewAgent,
    TwoLoopResearchOrchestrator,
    default_review,
)
from farm_agent.research_agents import OpenAICompatibleJsonModel
from scripts.run_v2_two_loop_experiment import run_round


CONTROL_SCHEMA = "island_autonomous_loop_v1"
DEFAULT_STOP_SCORE = 120_000.0


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _new_control(loop_id: str) -> dict[str, Any]:
    return {
        "schema": CONTROL_SCHEMA,
        "loop_id": loop_id,
        "status": "running",
        "next_cycle": 0,
        "cycles": [],
        "stop_event": None,
        "updated_at": _now(),
    }


def _set_control(control: dict[str, Any], path: Path, **changes: Any) -> None:
    control.update(changes)
    control["updated_at"] = _now()
    _write_json(path, control)


def _configured_review(use_llm: bool):
    if not use_llm:
        return default_review
    names = ("RESEARCH_LLM_BASE_URL", "RESEARCH_LLM_API_KEY", "RESEARCH_LLM_MODEL")
    values = {name: os.environ.get(name, "") for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ValueError(
            "--review-llm requires environment variables: " + ", ".join(missing)
        )
    return LLMReviewAgent(OpenAICompatibleJsonModel(
        base_url=values["RESEARCH_LLM_BASE_URL"],
        api_key=values["RESEARCH_LLM_API_KEY"],
        model=values["RESEARCH_LLM_MODEL"],
    ))


def _scan_stop(output_dir: Path, threshold: float) -> dict[str, Any] | None:
    """Find a real zero-error label at or above the discovery threshold."""
    candidates: list[dict[str, Any]] = []
    for label_path in sorted(output_dir.rglob("*_labels.jsonl")):
        try:
            lines = label_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line_number, line in enumerate(lines, start=1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if int(row.get("agent_error_turns", 0)) != 0:
                continue
            score_key = next((key for key in ("own_score", "final_score", "score") if key in row), None)
            if score_key is None:
                continue
            score = float(row[score_key])
            if score >= threshold:
                candidates.append({
                    "detected_at": _now(),
                    "threshold": threshold,
                    "score": score,
                    "score_key": score_key,
                    "label_file": str(label_path.resolve()),
                    "line": line_number,
                    "episode_id": row.get("episode_id"),
                    "genome_id": row.get("genome_id"),
                    "executor_profile": row.get("executor_profile", row.get("executor_id")),
                    "opponent": row.get("opponent", row.get("environment_opponent")),
                    "seed": row.get("seed"),
                    "seat": row.get("seat"),
                    "agent_error_turns": 0,
                })
    return max(candidates, key=lambda item: item["score"], default=None)


def _manifest_for_cycle(
    *, args: argparse.Namespace, cycle_index: int, cycle_dir: Path,
    source_labels: Path | None,
) -> CycleManifest:
    budget = CycleBudget(
        macro_r1_candidates=args.macro_r1,
        macro_r2_candidates=args.macro_r2,
        execution_r1_candidates=args.execution_r1,
        execution_r2_candidates=args.execution_r2,
        max_outer_cycles=1,
    )
    start_seed = args.start_seed + cycle_index * args.seed_stride
    return CycleManifest(
        cycle_id=f"{args.loop_id}-cycle-{cycle_index:03d}",
        outer_iteration=cycle_index,
        output_dir=str(cycle_dir),
        fixed_executor_id=args.fixed_executor,
        opponents=tuple(args.opponents),
        seeds=tuple(range(start_seed, start_seed + args.seeds)),
        seats=(0, 1) if args.dual_seat else (0,),
        objective="maximize own terminal score with no Agent errors",
        budget=budget,
        parent_cycle_id=(
            f"{args.loop_id}-cycle-{cycle_index - 1:03d}" if cycle_index else None
        ),
        parameters={
            "source_v1_labels": str(source_labels.resolve()) if source_labels else None,
            "rollout_workers": args.workers,
            "island_migration_count": args.migration_count,
            "autonomous_loop_id": args.loop_id,
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--loop-id", default="island-autonomous")
    parser.add_argument("--max-cycles", type=int, default=3)
    parser.add_argument("--macro-r1", type=int, default=1000)
    parser.add_argument("--macro-r2", type=int, default=500)
    parser.add_argument("--execution-r1", type=int, default=50)
    parser.add_argument("--execution-r2", type=int, default=50)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=70400)
    parser.add_argument("--seed-stride", type=int, default=100)
    parser.add_argument("--opponents", nargs="+", default=["pass", "random"])
    parser.add_argument("--dual-seat", action="store_true")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--migration-count", type=int, default=1)
    parser.add_argument("--fixed-executor", default="E2_transport_chain")
    parser.add_argument("--source-labels", type=Path)
    parser.add_argument("--stop-score", type=float, default=DEFAULT_STOP_SCORE)
    parser.add_argument("--review-llm", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    if args.max_cycles < 1 or args.seeds < 1 or args.workers < 1:
        parser.error("max-cycles, seeds and workers must be positive")
    if any(value < 1 for value in (args.macro_r1, args.macro_r2, args.execution_r1, args.execution_r2)):
        parser.error("all round budgets must be positive")
    if args.source_labels and not args.source_labels.exists():
        parser.error(f"source labels not found: {args.source_labels}")

    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    control_path = output_dir / "autonomous_state.json"
    if control_path.exists():
        control = _read_json(control_path)
        if control.get("schema") != CONTROL_SCHEMA:
            raise ValueError("autonomous control state schema mismatch")
        if control.get("status") in {"completed", "stopped", "paused"} and not args.resume:
            print(json.dumps({"status": control["status"], "message": "use --resume to continue"}, ensure_ascii=False))
            return 0
    else:
        control = _new_control(args.loop_id)
        _write_json(control_path, control)

    review = _configured_review(args.review_llm)
    start_cycle = int(control.get("next_cycle", 0))
    if start_cycle >= args.max_cycles:
        _set_control(control, control_path, status="completed", stop_reason="max_cycles_reached")
        return 0

    for cycle_index in range(start_cycle, args.max_cycles):
        cycle_dir = output_dir / f"cycle_{cycle_index:03d}"
        cycle_dir.mkdir(parents=True, exist_ok=True)
        previous_cycle = output_dir / f"cycle_{cycle_index - 1:03d}" / "macro_r2_labels.jsonl"
        source_labels = args.source_labels if cycle_index == 0 and args.source_labels else None
        if source_labels is None and previous_cycle.exists():
            source_labels = previous_cycle
        manifest = _manifest_for_cycle(
            args=args, cycle_index=cycle_index, cycle_dir=cycle_dir,
            source_labels=source_labels,
        )
        manifest_path = cycle_dir / "cycle_manifest.json"
        manifest.write(manifest_path)
        state_path = cycle_dir / "cycle_state.json"
        state = CycleState.load(state_path) if state_path.exists() else None
        _set_control(control, control_path, status="running", next_cycle=cycle_index)
        try:
            result = TwoLoopResearchOrchestrator(
                runner=run_round, review=review,
            ).run_cycle(manifest, state=state, state_path=state_path)
        except Exception as exc:
            _set_control(
                control, control_path, status="paused",
                stop_reason=f"controller_exception:{type(exc).__name__}", error=str(exc),
            )
            raise

        stop_event = _scan_stop(output_dir, args.stop_score)
        cycle_record = {
            "cycle_index": cycle_index,
            "cycle_id": manifest.cycle_id,
            "manifest": str(manifest_path.resolve()),
            "state": str(state_path.resolve()),
            "status": result.status,
            "phase": result.phase,
            "completed_rounds": list(result.completed_rounds),
            "review": result.review,
            "stop_event": stop_event,
            "finished_at": _now(),
        }
        control.setdefault("cycles", []).append(cycle_record)
        if stop_event:
            alert_path = output_dir / "120k_alert.json"
            _write_json(alert_path, stop_event)
            _set_control(
                control, control_path, status="paused", next_cycle=cycle_index,
                stop_event=stop_event,
                stop_reason="candidate_discovery_score_at_least_threshold",
            )
            print(json.dumps({"status": "paused", "reason": "120k gate", "alert": stop_event}, ensure_ascii=False, indent=2))
            return 0
        if result.status != "completed":
            _set_control(
                control, control_path, status=result.status, next_cycle=cycle_index,
                stop_reason=result.stop_reason,
            )
            print(json.dumps({"status": result.status, "cycle": cycle_index, "reason": result.stop_reason}, ensure_ascii=False, indent=2))
            return 0
        if (result.review or {}).get("decision") != "continue":
            _set_control(
                control, control_path, status="paused", next_cycle=cycle_index,
                stop_reason="review_gate_not_continue",
            )
            return 0
        _set_control(control, control_path, status="running", next_cycle=cycle_index + 1)

    _set_control(
        control, control_path, status="completed",
        stop_reason="max_cycles_reached", next_cycle=args.max_cycles,
    )
    print(json.dumps({
        "status": "completed", "cycles": args.max_cycles,
        "control": str(control_path.resolve()),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
