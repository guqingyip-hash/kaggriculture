"""Run a resumable, bounded optimization-agent control loop.

This is deliberately a *control-plane* entry point: it never imports the
competition ``main.py``.  All experiment work is delegated to the existing
V2 two-loop runner, whose JSONL collectors already resume by episode id.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.dual_loop_orchestrator import CycleBudget, CycleManifest, CycleState, TwoLoopResearchOrchestrator
from farm_agent.optimization_agent_loop import OptimizationLoopState, route_change
from farm_agent.llm_genome_patch import apply_llm_execution_patch, apply_llm_genome_patch, apply_llm_phase_patch, patch_contract, validate_search_space_patch
from farm_agent.research_agents import OpenAICompatibleJsonModel
from farm_agent.unified_genome_v2 import unified_genome_v2_from_dict
from scripts.run_v2_two_loop_experiment import run_round


def _write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _bootstrap_change(review_path: Path) -> dict[str, Any]:
    review = _read(review_path)
    change = review.get("genome_patch") or review.get("change_request")
    if not isinstance(change, dict):
        raise ValueError("bootstrap review has no validated change request")
    change = dict(change)
    change["source_review_path"] = str(review_path.resolve())
    return change


def _variation_policy_name(state: OptimizationLoopState) -> str:
    """Coarse-to-fine schedule for one 20-cycle research period."""
    if state.search_mode == "fine":
        return "fine_v1"
    if state.iteration < 5:
        return "explore_v1"
    if state.iteration < 12:
        return "balanced_v1"
    if state.iteration < 18:
        return "fine_v1"
    return "verify_v1"


def _cycle_record(state: OptimizationLoopState, output_dir: Path, change: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    route = route_change(change)
    cycle_dir = output_dir / f"cycle_{state.iteration:04d}_{route.experiment_family}"
    cycle_dir.mkdir(parents=True, exist_ok=True)
    parameters: dict[str, Any] = {
        "rollout_workers": args.workers,
        "change_layer": route.change_layer,
        "experiment_family": route.experiment_family,
        "variation_policy": _variation_policy_name(state),
        "search_mode": state.search_mode,
    }
    budget_values = {
        "macro_r1": args.macro_r1, "macro_r2": args.macro_r2,
        "execution_r1": args.execution_r1, "execution_r2": args.execution_r2,
    }
    if route.change_layer == "search_space":
        requested_budget = change.get("search_space", {}).get("experiment_budget", {})
        budget_values.update({key: int(value) for key, value in requested_budget.items() if key in budget_values})
    source_review = change.get("source_review_path")
    if route.experiment_family == "phase_control":
        if not source_review:
            raise ValueError("phase-control route requires an audited source review artifact")
        source = _read(Path(source_review))
        patch = source.get("genome_patch", {})
        seed_genome = patch.get("candidate_genome") or source.get("audit", {}).get("incumbent", {}).get("genome")
        if not isinstance(seed_genome, dict):
            raise ValueError("phase-control source review has no incumbent genome")
        seed_review = cycle_dir / "phase_seed_review.json"
        _write(seed_review, {"audit": {"incumbent": {"genome": seed_genome, "score": source.get("audit", {}).get("incumbent", {}).get("score")}}, "source_review": source_review})
        parameters["phase_only_incumbent_review"] = str(seed_review.resolve())
    elif route.experiment_family == "macro_control":
        if not source_review:
            raise ValueError("macro-control route requires an audited source review artifact")
        source = _read(Path(source_review))
        patch = source.get("genome_patch", {})
        seed_genome = patch.get("candidate_genome") or source.get("audit", {}).get("incumbent", {}).get("genome")
        if not isinstance(seed_genome, dict):
            raise ValueError("macro-control source review has no incumbent genome")
        seed_review = cycle_dir / "macro_seed_review.json"
        _write(seed_review, {"audit": {"incumbent": {"genome": seed_genome, "score": source.get("audit", {}).get("incumbent", {}).get("score")}}, "source_review": source_review})
        parameters["macro_only_incumbent_review"] = str(seed_review.resolve())
    else:
        if not source_review:
            raise ValueError("execution route requires its validated review artifact")
        # The direct paired executor collector has a distinct state file: it
        # is not permitted to reuse the macro runner because that would change
        # the strategy while testing an execution patch.
        state_path = cycle_dir / "execution_cycle_state.json"
        return {
            "cycle_id": f"{state.loop_id}-cycle-{state.iteration:04d}",
            "manifest_path": str((cycle_dir / "execution_r1_manifest.json").resolve()),
            "state_path": str(state_path.resolve()), "output_dir": str(cycle_dir.resolve()),
            "change_layer": route.change_layer, "experiment_family": route.experiment_family,
            "source_review_path": str(Path(source_review).resolve()), "execution_patch": True,
        }
    manifest = CycleManifest(
        cycle_id=f"{state.loop_id}-cycle-{state.iteration:04d}", outer_iteration=state.iteration,
        output_dir=str(cycle_dir), fixed_executor_id="E2_transport_chain",
        opponents=tuple(args.opponents), seeds=tuple(range(args.start_seed + state.iteration * args.seed_stride, args.start_seed + state.iteration * args.seed_stride + args.seeds)),
        seats=(0,), budget=CycleBudget(budget_values["macro_r1"], budget_values["macro_r2"], budget_values["execution_r1"], budget_values["execution_r2"], 1),
        parameters=parameters,
    )
    manifest_path, cycle_state_path = cycle_dir / "cycle_manifest.json", cycle_dir / "cycle_state.json"
    manifest.write(manifest_path)
    return {"cycle_id": manifest.cycle_id, "manifest_path": str(manifest_path.resolve()), "state_path": str(cycle_state_path.resolve()), "output_dir": str(cycle_dir.resolve()), "change_layer": route.change_layer, "source_review_path": str(Path(source_review).resolve()) if source_review else None}


def _evidence(record: dict[str, Any]) -> dict[str, Any]:
    if record.get("execution_patch"):
        result = _read(Path(record["output_dir"]) / "execution_r2_aggregate.json")
        labels = Path(record["output_dir"]) / "execution_r2_labels.jsonl"
        values = [json.loads(line) for line in labels.read_text(encoding="utf-8").splitlines() if line.strip()]
        heldout = {
            "complete": bool(result.get("held_out", False)),
            "agent_error_turns": int(result.get("agent_error_turns", -1)),
            "seed_count": int(result.get("seeds", 0)),
            "mean_score": float(result.get("candidate_mean_score", float("-inf"))),
        }
        return {
            "complete": bool(result.get("complete")), "agent_error_turns": int(result.get("agent_error_turns", -1)),
            "max_real_score": max((float(row["final_score"]) for row in values), default=0.0),
            "execution_patch": result, "heldout": heldout,
        }
    cycle_state = CycleState.load(Path(record["state_path"]))
    rounds = cycle_state.round_results
    required = ("macro_r1", "macro_r2", "execution_r1", "execution_r2")
    complete = all(name in rounds and rounds[name].get("status") == "completed" for name in required)
    errors = sum(int(rounds.get(name, {}).get("agent_error_turns", 0)) for name in required)
    scores = [float(rounds.get(name, {}).get("metadata", {}).get("max_score", 0.0)) for name in required]
    return {
        "complete": complete,
        "agent_error_turns": errors,
        "max_real_score": max(scores, default=0.0),
        "rounds": rounds,
        "heldout": dict(record.get("heldout", {})),
    }


def _status(path: Path, state: OptimizationLoopState) -> None:
    _write(path, {"schema": "optimization_agent_status_v1", **state.to_dict()})


def _dotenv(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if path.exists():
        for raw in path.read_text(encoding="utf-8").splitlines():
            if "=" in raw and not raw.lstrip().startswith("#"):
                key, value = raw.split("=", 1); result[key.strip()] = value.strip().strip("'\"")
    return result


def _review_change(
    record: dict[str, Any],
    evidence: dict[str, Any],
    env_file: Path,
    *,
    retry_reason: str | None = None,
) -> dict[str, Any]:
    if record.get("execution_patch"):
        source = _read(Path(record["source_review_path"]))
        incumbent = source.get("audit", {}).get("incumbent", {})
        if not isinstance(incumbent.get("genome"), dict):
            raise ValueError("execution review source has no audited incumbent genome")
    else:
        aggregate = _read(Path(record["output_dir"]) / "macro_r2_aggregate.json")
        incumbent = aggregate["rows"][0]
    env = _dotenv(env_file)
    needed = ("RESEARCH_LLM_BASE_URL", "RESEARCH_LLM_API_KEY", "RESEARCH_LLM_MODEL")
    if any(not env.get(name) for name in needed):
        raise ValueError("missing LLM configuration in .env")
    model = OpenAICompatibleJsonModel(base_url=env[needed[0]], api_key=env[needed[1]], model=env[needed[2]])
    retry_instruction = ""
    if retry_reason:
        retry_instruction = (
            " Your immediately previous proposal was rejected because "
            f"{retry_reason}. Return a fresh request with at least one actual field "
            "change; if no numeric change is justified, select search_space instead."
        )
    response = model.complete_json(
        system=("You are a bounded optimization research controller. Return JSON with one mandatory change_request. "
                "Choose exactly one layer macro, phase, execution, or search_space. Do not propose code edits. "
                "For macro/phase/execution include numeric changes; for search_space include mode and gene_groups."),
        task="Choose the next causally isolated experiment using only real rollout evidence." + retry_instruction,
        payload={"evidence": evidence, "incumbent": incumbent, "contract": patch_contract()},
    )
    requested = response.get("change_request", response)
    raw_path = Path(record["output_dir"]) / "llm_review_raw.json"
    _write(raw_path, {"response": response})
    aliases = {"phase_control": "phase", "macro_control": "macro", "execution_matched": "execution", "search": "search_space"}
    raw_layer = requested.get("change_layer", requested.get("layer", ""))
    layer = aliases.get(str(raw_layer).strip().lower(), str(raw_layer).strip().lower())
    changes = requested.get("changes", requested.get("numeric_changes", {}))
    base = unified_genome_v2_from_dict(incumbent["genome"])
    if layer == "macro":
        _, patch = apply_llm_genome_patch(base, changes)
    elif layer == "phase":
        _, patch = apply_llm_phase_patch(base, changes)
    elif layer == "execution":
        _, patch = apply_llm_execution_patch(base, changes)
    elif layer == "search_space":
        patch = {"change_layer": layer, "search_space": validate_search_space_patch(requested.get("search_space", {}))}
    else:
        raise ValueError("LLM selected an unknown layer")
    patch["change_layer"] = layer
    artifact = {"audit": {"incumbent": {"genome": asdict(base), "score": incumbent.get("mean_score")}}, "evidence": evidence, "review": response, "genome_patch": patch}
    path = Path(record["output_dir"]) / "llm_review.json"; _write(path, artifact)
    patch["source_review_path"] = str(path.resolve())
    return {"change_request": patch, "artifact": str(path.resolve())}


def _is_recoverable_llm_request_error(error: Exception) -> bool:
    """Return true for an LLM proposal that is invalid but safe to retry.

    Environment failures, missing credentials, missing evidence and network
    failures remain safety pauses.  Bounded-patch schema failures are a normal
    language-model formatting error: re-ask once, then use the constrained
    exploration fallback rather than abandoning an otherwise healthy loop.
    """
    if not isinstance(error, ValueError):
        return False
    message = str(error).lower()
    recoverable_markers = (
        "must contain at least one",
        "llm selected",
        "genome patch",
        "phase patch",
        "execution patch",
        "search_space",
    )
    return any(marker in message for marker in recoverable_markers)


def _noop_recovery_review(record: dict[str, Any], error: Exception) -> dict[str, Any]:
    """Create an auditable bounded fallback after two no-op review attempts."""
    source = record.get("source_review_path")
    if not source:
        raise ValueError("no-op recovery requires the audited source review")
    change = {
        "change_layer": "search_space",
        "search_space": {
            "mode": "expand",
            "gene_groups": ["livestock", "crop_market"],
            "experiment_budget": {},
        },
        "source_review_path": str(Path(source).resolve()),
        "recovery": {
            "kind": "llm_noop_fallback",
            "reason": str(error),
            "fixed_layers": ["phase", "execution"],
        },
    }
    artifact_path = Path(record["output_dir"]) / "llm_noop_recovery.json"
    _write(artifact_path, {"schema": "optimization_loop_noop_recovery_v1", "change_request": change})
    return {"change_request": change, "artifact": str(artifact_path.resolve()), "recovery": change["recovery"]}


def _run_execution_patch_cycle(record: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    """Run R1 then a 40-seed held-out R2 only after a positive R1 control."""
    out = Path(record["output_dir"]); review = Path(record["source_review_path"])
    state_path = Path(record["state_path"])

    def call(*items: str) -> None:
        subprocess.run([sys.executable, *items], cwd=ROOT, check=True)

    r1_manifest, r1_labels, r1_aggregate = (out / "execution_r1_manifest.json", out / "execution_r1_labels.jsonl", out / "execution_r1_aggregate.json")
    r2_manifest, r2_labels, r2_aggregate = (out / "execution_r2_manifest.json", out / "execution_r2_labels.jsonl", out / "execution_r2_aggregate.json")
    if not r1_manifest.exists():
        call("scripts/build_execution_patch_experiment.py", str(review), "--seeds", str(args.seeds), "--start-seed", str(args.start_seed), "--output", str(r1_manifest))
    call("scripts/collect_execution_matched.py", str(r1_manifest), "--output", str(r1_labels), "--resume")
    call("scripts/aggregate_execution_patch.py", str(r1_labels), str(r1_manifest), "--output", str(r1_aggregate))
    r1 = _read(r1_aggregate)
    # A loser is still valid evidence: promote it to review without spending
    # the 40-seed budget.  A positive result must clear held-out before it can
    # affect the next controller request.
    if bool(r1["candidate_beats_baseline"]):
        if not r2_manifest.exists():
            call("scripts/build_execution_patch_experiment.py", str(review), "--seeds", "40", "--start-seed", str(args.start_seed + 10_000), "--output", str(r2_manifest))
        call("scripts/collect_execution_matched.py", str(r2_manifest), "--output", str(r2_labels), "--resume")
        call("scripts/aggregate_execution_patch.py", str(r2_labels), str(r2_manifest), "--output", str(r2_aggregate))
    else:
        # Preserve a uniform R2 evidence path without pretending R1 was a
        # held-out win.  It is deliberately marked as rejected.
        _write(r2_aggregate, {**r1, "held_out": False, "candidate_beats_baseline": False})
        r2_labels.write_text(r1_labels.read_text(encoding="utf-8"), encoding="utf-8")
    _write(state_path, {"status": "completed", "r1": str(r1_aggregate.resolve()), "r2": str((out / "execution_r2_aggregate.json").resolve())})
    return {"status": "completed", "stop_reason": None, "completed_rounds": ["execution_r1", "execution_r2"]}


def _run_heldout_if_promoted(record: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    """Require a 40-seed real revalidation before a macro/phase winner moves on."""
    out = Path(record["output_dir"])
    source = _read(Path(record["source_review_path"]))
    incumbent_score = float(source.get("audit", {}).get("incumbent", {}).get("score", float("inf")))
    aggregate = out / "macro_r2_aggregate.json"
    population, labels, report = out / "heldout_population.json", out / "heldout_labels.jsonl", out / "heldout_aggregate.json"
    if not population.exists():
        completed = subprocess.run(
            [sys.executable, "scripts/build_heldout_population.py", str(aggregate), "--minimum-mean-score", str(incumbent_score), "--output", str(population)],
            cwd=ROOT, text=True, capture_output=True,
        )
        if completed.returncode != 0:
            _write(out / "heldout_not_triggered.json", {"reason": "no_r2_mean_above_incumbent", "incumbent_mean_score": incumbent_score, "detail": completed.stderr[-1000:]})
            return {"complete": False, "triggered": False, "reason": "no_r2_mean_above_incumbent"}
    command = [sys.executable, "scripts/collect_unified_v2_rollouts.py", str(population), "--opponents", *args.opponents,
               "--seeds", str(args.heldout_seeds), "--start-seed", str(args.start_seed + 50_000), "--output", str(labels), "--resume", "--workers", str(args.workers), "--single-balanced-seat"]
    subprocess.run(command, cwd=ROOT, check=True)
    subprocess.run([sys.executable, "scripts/aggregate_unified_v2_rollouts.py", str(labels), "--minimum-seeds", str(args.heldout_seeds), "--output", str(report)], cwd=ROOT, check=True)
    aggregate = _read(report)
    rows = aggregate.get("rows", [])
    if len(rows) != 1:
        raise ValueError("held-out aggregation must contain exactly one promoted candidate")
    top = rows[0]
    return {
        "complete": True,
        "triggered": True,
        "agent_error_turns": 0,
        "seed_count": int(top["seed_count"]),
        "mean_score": float(top["mean_score"]),
        "worst_seed_score": float(top["worst_seed_score"]),
        "best_seed_score": float(top["best_seed_score"]),
        "report_path": str(report.resolve()),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--loop-id", default="optimization-agent")
    parser.add_argument("--bootstrap-review", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-cycles", type=int, default=20, help="One bounded research period; use 0 only for explicit unlimited research.")
    parser.add_argument("--macro-r1", type=int, default=1000); parser.add_argument("--macro-r2", type=int, default=500)
    parser.add_argument("--execution-r1", type=int, default=10); parser.add_argument("--execution-r2", type=int, default=10)
    parser.add_argument("--seeds", type=int, default=2); parser.add_argument("--start-seed", type=int, default=73000); parser.add_argument("--seed-stride", type=int, default=100)
    parser.add_argument("--opponents", nargs="+", default=["pass", "random"]); parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--heldout-seeds", type=int, default=40)
    parser.add_argument("--source-labels")
    args = parser.parse_args()
    if args.max_cycles < 0 or args.workers < 1 or args.seeds < 1:
        parser.error("max-cycles, workers and seeds must be non-negative/positive")
    output_dir = args.output_dir.resolve(); output_dir.mkdir(parents=True, exist_ok=True)
    state_path, status_path = output_dir / "loop_state.json", output_dir / "status.json"
    if state_path.exists():
        if not args.resume:
            parser.error("loop state exists; use --resume")
        state = OptimizationLoopState.load(state_path)
        if args.resume and state.stage == "paused" and str(state.stop_reason).startswith("review_adapter_error:"):
            state.stage, state.stop_reason = "review_cycle", None
            state.event("review_retry_requested")
            state.checkpoint(state_path); _status(status_path, state)
        elif args.resume and state.stage == "paused" and str(state.stop_reason).startswith("runner_exception:"):
            # The inner runner persists a round checkpoint.  A manual or
            # power-loss restart may therefore resume only the unfinished
            # episodes, but never bypass a data-integrity pause.
            state.stage, state.stop_reason = "run_cycle", None
            state.event("runner_retry_requested")
            state.checkpoint(state_path); _status(status_path, state)
    else:
        if not args.bootstrap_review:
            parser.error("first start requires --bootstrap-review")
        state = OptimizationLoopState(args.loop_id, str(output_dir))
        state.set_pending_change(_bootstrap_change(args.bootstrap_review))
        state.checkpoint(state_path); _status(status_path, state)

    while state.stage not in {"paused", "stopped"} and (args.max_cycles == 0 or state.iteration < args.max_cycles):
        if state.stage == "build_cycle":
            record = _cycle_record(state, output_dir, state.pending_change or {}, args)
            state.register_cycle(record); state.checkpoint(state_path); _status(status_path, state)
        if state.stage == "run_cycle":
            record = state.current_cycle or {}
            if record.get("execution_patch"):
                result = _run_execution_patch_cycle(record, args)
                state.register_cycle_result(result)
            else:
                manifest = CycleManifest.from_dict(_read(Path(record["manifest_path"])))
                old = CycleState.load(Path(record["state_path"])) if Path(record["state_path"]).exists() else None
                result = TwoLoopResearchOrchestrator(runner=run_round).run_cycle(manifest, state=old, state_path=Path(record["state_path"]))
                if result.status == "completed":
                    try:
                        record["heldout"] = _run_heldout_if_promoted(record, args)
                    except Exception as exc:
                        state.register_cycle_result({"status": "paused", "stop_reason": f"heldout_exception:{type(exc).__name__}", "completed_rounds": result.completed_rounds})
                        state.event("safe_pause", reason="heldout_exception", message=str(exc))
                        state.checkpoint(state_path); _status(status_path, state)
                        continue
                state.register_cycle_result({"status": result.status, "stop_reason": result.stop_reason, "completed_rounds": result.completed_rounds})
            state.checkpoint(state_path); _status(status_path, state)
        if state.stage == "audit_cycle":
            state.audit_cycle(_evidence(state.current_cycle or {})); state.checkpoint(state_path); _status(status_path, state)
        if state.stage == "review_cycle":
            try:
                review = _review_change(state.current_cycle or {}, (state.current_cycle or {}).get("evidence", {}), ROOT / ".env")
                state.complete_review(review); state.checkpoint(state_path); _status(status_path, state)
            except Exception as exc:
                if _is_recoverable_llm_request_error(exc):
                    try:
                        review = _review_change(
                            state.current_cycle or {},
                            (state.current_cycle or {}).get("evidence", {}),
                            ROOT / ".env",
                            retry_reason=str(exc),
                        )
                        state.event("review_request_recovered_by_llm", message=str(exc))
                    except Exception as retry_exc:
                        if not _is_recoverable_llm_request_error(retry_exc):
                            state.stage, state.stop_reason = "paused", f"review_adapter_error:{type(retry_exc).__name__}"
                            state.event("safe_pause", reason=state.stop_reason, message=str(retry_exc)); state.checkpoint(state_path); _status(status_path, state)
                            continue
                        review = _noop_recovery_review(state.current_cycle or {}, retry_exc)
                        state.event("review_request_recovered_by_fallback", message=str(retry_exc))
                    state.complete_review(review); state.checkpoint(state_path); _status(status_path, state)
                    continue
                state.stage, state.stop_reason = "paused", f"review_adapter_error:{type(exc).__name__}"
                state.event("safe_pause", reason=state.stop_reason, message=str(exc)); state.checkpoint(state_path); _status(status_path, state)
    if state.stage not in {"paused", "stopped"} and args.max_cycles > 0 and state.iteration >= args.max_cycles:
        state.stage, state.stop_reason = "stopped", "research_period_completed_20_cycles"
        state.event("period_stop_gate_triggered", completed_cycles=state.iteration)
        state.checkpoint(state_path); _status(status_path, state)
    print(json.dumps({"state": str(state_path), "status": state.stage, "reason": state.stop_reason}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    # V3.1 retains this established public entry point while delegating to the
    # V3 macro/execution dispatcher.  The legacy V2 path remains available for
    # reproducing its historical experiments.
    if "--v3-alternating" in sys.argv:
        sys.argv.remove("--v3-alternating")
        from scripts.run_alternating_v3_1_loop import main as run_v3_main
        raise SystemExit(run_v3_main())
    raise SystemExit(main())
