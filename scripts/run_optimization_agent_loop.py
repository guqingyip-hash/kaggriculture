"""Run a resumable, bounded optimization-agent control loop.

This is deliberately a *control-plane* entry point: it never imports the
competition ``main.py``.  All experiment work is delegated to the existing
V2 two-loop runner, whose JSONL collectors already resume by episode id.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
from dataclasses import asdict
import json
from pathlib import Path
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


def _cycle_record(state: OptimizationLoopState, output_dir: Path, change: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    route = route_change(change)
    cycle_dir = output_dir / f"cycle_{state.iteration:04d}_{route.experiment_family}"
    cycle_dir.mkdir(parents=True, exist_ok=True)
    parameters: dict[str, Any] = {"rollout_workers": args.workers, "change_layer": route.change_layer, "experiment_family": route.experiment_family}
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
        if source_review:
            parameters["llm_genome_patch"] = source_review
    else:
        # Execution-specific controls are evaluated by the existing execution
        # rounds after a fixed macro R2 population.  Do not claim this is a
        # macro mutation: the route is retained in the manifest for audit.
        parameters["source_v1_labels"] = args.source_labels or None
    manifest = CycleManifest(
        cycle_id=f"{state.loop_id}-cycle-{state.iteration:04d}", outer_iteration=state.iteration,
        output_dir=str(cycle_dir), fixed_executor_id="E2_transport_chain",
        opponents=tuple(args.opponents), seeds=tuple(range(args.start_seed + state.iteration * args.seed_stride, args.start_seed + state.iteration * args.seed_stride + args.seeds)),
        seats=(0,), budget=CycleBudget(args.macro_r1, args.macro_r2, args.execution_r1, args.execution_r2, 1),
        parameters=parameters,
    )
    manifest_path, cycle_state_path = cycle_dir / "cycle_manifest.json", cycle_dir / "cycle_state.json"
    manifest.write(manifest_path)
    return {"cycle_id": manifest.cycle_id, "manifest_path": str(manifest_path.resolve()), "state_path": str(cycle_state_path.resolve()), "output_dir": str(cycle_dir.resolve()), "change_layer": route.change_layer}


def _evidence(record: dict[str, Any]) -> dict[str, Any]:
    cycle_state = CycleState.load(Path(record["state_path"]))
    rounds = cycle_state.round_results
    required = ("macro_r1", "macro_r2", "execution_r1", "execution_r2")
    complete = all(name in rounds and rounds[name].get("status") == "completed" for name in required)
    errors = sum(int(rounds.get(name, {}).get("agent_error_turns", 0)) for name in required)
    scores = [float(rounds.get(name, {}).get("metadata", {}).get("max_score", 0.0)) for name in required]
    return {"complete": complete, "agent_error_turns": errors, "max_real_score": max(scores, default=0.0), "rounds": rounds}


def _status(path: Path, state: OptimizationLoopState) -> None:
    _write(path, {"schema": "optimization_agent_status_v1", **state.to_dict()})


def _dotenv(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if path.exists():
        for raw in path.read_text(encoding="utf-8").splitlines():
            if "=" in raw and not raw.lstrip().startswith("#"):
                key, value = raw.split("=", 1); result[key.strip()] = value.strip().strip("'\"")
    return result


def _review_change(record: dict[str, Any], evidence: dict[str, Any], env_file: Path) -> dict[str, Any]:
    aggregate = _read(Path(record["output_dir"]) / "macro_r2_aggregate.json")
    incumbent = aggregate["rows"][0]
    env = _dotenv(env_file)
    needed = ("RESEARCH_LLM_BASE_URL", "RESEARCH_LLM_API_KEY", "RESEARCH_LLM_MODEL")
    if any(not env.get(name) for name in needed):
        raise ValueError("missing LLM configuration in .env")
    model = OpenAICompatibleJsonModel(base_url=env[needed[0]], api_key=env[needed[1]], model=env[needed[2]])
    response = model.complete_json(
        system=("You are a bounded optimization research controller. Return JSON with one mandatory change_request. "
                "Choose exactly one layer macro, phase, execution, or search_space. Do not propose code edits. "
                "For macro/phase/execution include numeric changes; for search_space include mode and gene_groups."),
        task="Choose the next causally isolated experiment using only real rollout evidence.",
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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--loop-id", default="optimization-agent")
    parser.add_argument("--bootstrap-review", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-cycles", type=int, default=1, help="Use 0 for no controller-side cycle limit.")
    parser.add_argument("--macro-r1", type=int, default=1000); parser.add_argument("--macro-r2", type=int, default=500)
    parser.add_argument("--execution-r1", type=int, default=10); parser.add_argument("--execution-r2", type=int, default=10)
    parser.add_argument("--seeds", type=int, default=2); parser.add_argument("--start-seed", type=int, default=73000); parser.add_argument("--seed-stride", type=int, default=100)
    parser.add_argument("--opponents", nargs="+", default=["pass", "random"]); parser.add_argument("--workers", type=int, default=4)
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
            record = state.current_cycle or {}; manifest = CycleManifest.from_dict(_read(Path(record["manifest_path"])))
            old = CycleState.load(Path(record["state_path"])) if Path(record["state_path"]).exists() else None
            result = TwoLoopResearchOrchestrator(runner=run_round).run_cycle(manifest, state=old, state_path=Path(record["state_path"]))
            state.register_cycle_result({"status": result.status, "stop_reason": result.stop_reason, "completed_rounds": result.completed_rounds})
            state.checkpoint(state_path); _status(status_path, state)
        if state.stage == "audit_cycle":
            state.audit_cycle(_evidence(state.current_cycle or {})); state.checkpoint(state_path); _status(status_path, state)
        if state.stage == "review_cycle":
            try:
                review = _review_change(state.current_cycle or {}, (state.current_cycle or {}).get("evidence", {}), ROOT / ".env")
                state.complete_review(review); state.checkpoint(state_path); _status(status_path, state)
            except Exception as exc:
                state.stage, state.stop_reason = "paused", f"review_adapter_error:{type(exc).__name__}"
                state.event("safe_pause", reason=state.stop_reason, message=str(exc)); state.checkpoint(state_path); _status(status_path, state)
    print(json.dumps({"state": str(state_path), "status": state.stage, "reason": state.stop_reason}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
