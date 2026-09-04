"""Unattended, resumable V3.1 macro/execution optimization controller.

This is a control-plane program.  It never imports ``main.py`` and never
touches the submission entry point.  It delegates every game to the existing
resume-aware real-rollout collectors, checkpoints after each stage, and only
accepts real zero-error rollout evidence for promotion or stopping.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.research_agents import OpenAICompatibleJsonModel


DEFAULT_PANELS = ROOT / "runs" / "execution_v3_full" / "macro_panels.json"
DEFAULT_EXECUTION = ROOT / "runs" / "alternating_v3_1" / "execution_incumbent_E1.json"


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


def call(*args: str) -> None:
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def pid_is_alive(pid: int) -> bool:
    """Return whether a recorded controller process is still alive."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        query_limited_information = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(query_limited_information, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def active_child_processes(root: Path) -> list[str]:
    """Find surviving rollout children for this output directory on Windows.

    A controller can be killed while a subprocess continues.  In that case its
    PID lock is stale, but restarting would make two collectors contend for the
    same labels.  A resume must stop and let that child finish instead.
    """
    if os.name != "nt":
        return []
    marker = str(root.resolve()).lower()
    script_markers = (
        "run_macro_v3_cycles.py", "run_execution_v3_cycles.py",
        "collect_macro_v3_rollouts.py", "collect_execution_v3_rollouts.py",
        "joint_audit_v3.py",
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process | "
             "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"],
            check=True, capture_output=True, text=True,
        )
        records = json.loads(completed.stdout or "[]")
        if isinstance(records, dict):
            records = [records]
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return []
    result: list[str] = []
    for record in records:
        command = str(record.get("CommandLine") or "")
        lowered = command.lower()
        if marker in lowered and any(item in lowered for item in script_markers):
            result.append(f"pid={record.get('ProcessId')} {command}")
    return result


@contextmanager
def controller_lock(root: Path):
    """Give exactly one unattended controller ownership of one output root."""
    lock = root / "controller.lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as error:
        try:
            payload = json.loads(lock.read_text(encoding="utf-8"))
            owner = int(payload.get("pid", -1))
        except (OSError, ValueError, json.JSONDecodeError):
            owner = -1
        if pid_is_alive(owner):
            raise RuntimeError(f"controller already owns {root} (pid {owner})") from error
        # Keep stale-lock evidence rather than silently overwriting it.
        lock.replace(lock.with_suffix(".lock.stale"))
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(descriptor, json.dumps({"pid": os.getpid()}).encode("utf-8"))
        os.close(descriptor)
        yield
    finally:
        try:
            lock.unlink()
        except FileNotFoundError:
            pass


def initial_state(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "schema": "alternating_v3_1_loop_v1",
        "stage": "select_change",
        "outer_iteration": 0,
        "status": "running",
        "stop_reason": None,
        "current_macro": str(args.seed_panels.resolve()),
        "current_execution": str(args.execution.resolve()),
        "next_layer": "macro",
        "budget": {"macro_cycles": args.macro_cycles, "execution_cycles": args.execution_cycles,
                   "macro_population": args.macro_population, "execution_population": args.execution_population,
                   "seeds": args.seeds, "workers": args.workers},
        "completed": [],
        "events": [],
    }


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state["updated_at_utc"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
    write_json(root / "loop_state.json", state)
    write_json(root / "status.json", {
        "schema": "alternating_v3_1_status_v1", "stage": state["stage"],
        "outer_iteration": state["outer_iteration"], "status": state["status"],
        "stop_reason": state["stop_reason"], "next_layer": state["next_layer"],
        "current_macro": state["current_macro"], "current_execution": state["current_execution"],
        "completed_cycles": len(state["completed"]), "updated_at_utc": state["updated_at_utc"],
    })


def event(state: dict[str, Any], name: str, **details: Any) -> None:
    state["events"].append({"event": name, **details})


def cycle_dir(root: Path, state: dict[str, Any]) -> Path:
    return root / f"outer_{int(state['outer_iteration']):03d}"


def final_panels(block: Path) -> Path:
    state = read_json(block / "loop_state.json")
    if state.get("status") != "completed" or not state.get("completed"):
        raise RuntimeError("macro block did not complete")
    path = Path(state["completed"][-1]["macro_panels"])
    if not path.exists():
        raise RuntimeError("macro block has no final panel artifact")
    return path


def run_macro(root: Path, state: dict[str, Any]) -> Path:
    out = cycle_dir(root, state) / "macro"
    budget = state["budget"]
    layer = "phase" if state["next_layer"] == "phase" else "macro"
    call("scripts/run_macro_v3_cycles.py", state["current_macro"], state["current_execution"],
         "--output-dir", str(out), "--cycles", str(budget["macro_cycles"]),
         "--population-size", str(budget["macro_population"]), "--seeds", str(budget["seeds"]),
         "--workers", str(budget["workers"]), "--mutable-layer", layer, "--resume")
    return final_panels(out)


def run_execution(root: Path, state: dict[str, Any], panels: Path) -> Path:
    out = cycle_dir(root, state) / "execution"
    budget = state["budget"]
    call("scripts/run_execution_v3_cycles.py", str(panels), "--output-dir", str(out),
         "--cycles", str(budget["execution_cycles"]), "--population-size", str(budget["execution_population"]),
         "--seeds", str(budget["seeds"]), "--workers", str(budget["workers"]), "--resume")
    artifact = out / "execution_incumbent.json"
    call("scripts/select_execution_v3_incumbent.py", str(out), "--output", str(artifact),
         "--minimum-rollouts", str(max(2, budget["seeds"] * 2)))
    return artifact


def audit(root: Path, state: dict[str, Any], macro_new: Path, execution_new: Path, seeds: int) -> dict[str, Any]:
    """Run a matched 2x2 audit.

    Screening uses rotating small seed sets.  Any promotion decision uses a
    fixed held-out set so that a later candidate cannot win merely because it
    received an easier draw.
    """
    if seeds == 4:
        name, start_seed = "joint_audit", 120000 + state["outer_iteration"] * 1000
    else:
        name, start_seed = f"heldout_{seeds}", 180000
    out = cycle_dir(root, state) / name
    call("scripts/joint_audit_v3.py", "--macro-old", state["current_macro"], "--macro-new", str(macro_new),
         "--execution-old", state["current_execution"], "--execution-new", str(execution_new),
         "--output-dir", str(out), "--seeds", str(seeds), "--start-seed", str(start_seed),
         "--workers", str(state["budget"]["workers"]))
    report = read_json(out / "joint_audit_report.json")
    if any(int(row.get("agent_error_turns", 0)) for row in report["results"]):
        raise RuntimeError("joint audit contains agent errors")
    return report


def review(root: Path, state: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    env = dotenv(ROOT / ".env")
    required = ("RESEARCH_LLM_BASE_URL", "RESEARCH_LLM_API_KEY", "RESEARCH_LLM_MODEL")
    if any(not env.get(key) for key in required):
        raise RuntimeError("missing RESEARCH_LLM_* configuration; safe pause")
    model = OpenAICompatibleJsonModel(base_url=env[required[0]], api_key=env[required[1]], model=env[required[2]])
    response = model.complete_json(
        system=("You are a bounded Kaggriculture experiment reviewer. Return JSON only. "
                "Choose exactly one next_layer: macro, phase, execution, or search_space. "
                "You cannot edit code. Use only the measured report and give a short rationale."),
        task="Choose the next isolated layer after this real 2x2 audit.",
        payload={"joint_audit": report, "allowed_layers": ["macro", "phase", "execution", "search_space"]},
    )
    layer = str(response.get("next_layer", response.get("change_layer", ""))).strip().lower()
    if layer not in {"macro", "phase", "execution", "search_space"}:
        raise RuntimeError("LLM returned an invalid single-layer request")
    artifact = {"schema": "alternating_v3_1_llm_review_v1", "response": response, "next_layer": layer,
                "report_schema": report.get("schema"), "real_rollouts_only": True}
    write_json(cycle_dir(root, state) / "llm_review.json", artifact)
    return artifact


def rows_by_combination(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row["combination"]): row for row in report["results"]}


def screening_signal(report: dict[str, Any]) -> bool:
    """Decide whether the 12-seed promotion audit is worth its real budget."""
    rows = rows_by_combination(report)
    baseline = float(rows["M0_E0"]["mean_score"])
    return any(float(rows[name]["mean_score"]) > baseline for name in ("M1_E0", "M0_E1", "M1_E1"))


def robustly_better(candidate: dict[str, Any], baseline: dict[str, Any]) -> bool:
    """A modest effect-size gate for equal-seed, component-level promotion."""
    return (
        int(candidate.get("agent_error_turns", 1)) == 0
        and float(candidate["mean_score"]) >= float(baseline["mean_score"]) + 500.0
        and float(candidate["p10_score"]) >= float(baseline["p10_score"]) - 1000.0
    )


def promote_components(state: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    """Promote Macro and Execution independently when their own controls win."""
    rows = rows_by_combination(report)
    baseline = rows["M0_E0"]
    macro = robustly_better(rows["M1_E0"], baseline)
    execution = robustly_better(rows["M0_E1"], baseline)
    bundle = robustly_better(rows["M1_E1"], baseline)
    # Pure synergy is a valid paired incumbent only if neither isolated change
    # passes.  Otherwise keep the causally supported component promotion.
    if macro:
        state["current_macro"] = state["candidate_macro"]
    if execution:
        state["current_execution"] = state["candidate_execution"]
    if bundle and not macro and not execution:
        state["current_macro"], state["current_execution"] = (
            state["candidate_macro"], state["candidate_execution"]
        )
    return {"macro_promoted": macro, "execution_promoted": execution,
            "bundle_promoted": bool(bundle and not macro and not execution)}


def is_stable_120k(report: dict[str, Any]) -> bool:
    winner = report["winner"]
    return winner["combination"] == "M1_E1" and int(winner["agent_error_turns"]) == 0 and (
        float(winner["mean_score"]) >= 120000 and float(winner["p10_score"]) >= 120000
    )


def run_controller(args: argparse.Namespace, root: Path) -> int:
    state_path = root / "loop_state.json"
    if state_path.exists():
        if not args.resume:
            parser.error("state exists; use --resume")
        state = read_json(state_path)
        if state.get("status") == "paused":
            state.update({"status": "running", "stop_reason": None})
            event(state, "resume_requested")
        elif state.get("status") == "stopped" and state.get("stop_reason") == "research_period_completed":
            completed = int(state.get("outer_iteration", 0))
            if int(args.max_outer_cycles) <= completed:
                parser.error(
                    "the research period is complete; pass --max-outer-cycles "
                    "greater than the completed outer iteration to extend it"
                )
            state.update({"status": "running", "stop_reason": None})
            event(state, "research_period_extended", previous_completed=completed,
                  new_max_outer_cycles=int(args.max_outer_cycles))
        elif state.get("status") == "stopped":
            parser.error(
                "this controller stopped at a non-extendable Gate; inspect its "
                "evidence rather than overriding the stop state"
            )
    else:
        if not args.seed_panels.exists() or not args.execution.exists():
            parser.error("initial macro panels and execution incumbent must exist")
        state = initial_state(args)
    checkpoint(root, state)
    while state["status"] == "running" and int(state["outer_iteration"]) < args.max_outer_cycles:
        try:
            if state["stage"] == "select_change":
                state["stage"] = "build_cycle"; checkpoint(root, state)
            if state["stage"] == "build_cycle":
                out = cycle_dir(root, state); out.mkdir(parents=True, exist_ok=True)
                write_json(out / "manifest.json", {"schema": "alternating_v3_1_manifest_v1", "fixed_macro": state["current_macro"], "fixed_execution": state["current_execution"], "next_layer": state["next_layer"], "budget": state["budget"]})
                state["stage"] = "run_cycle"; checkpoint(root, state)
            if state["stage"] == "run_cycle":
                macro_new = run_macro(root, state); state["candidate_macro"] = str(macro_new.resolve()); checkpoint(root, state)
                execution_new = run_execution(root, state, macro_new); state["candidate_execution"] = str(execution_new.resolve()); state["stage"] = "audit_cycle"; checkpoint(root, state)
            if state["stage"] == "audit_cycle":
                report = audit(root, state, Path(state["candidate_macro"]), Path(state["candidate_execution"]), 4)
                state["audit_report"] = str((cycle_dir(root, state) / "joint_audit" / "joint_audit_report.json").resolve())
                state["screening_signal"] = screening_signal(report)
                if state["screening_signal"]:
                    heldout = audit(root, state, Path(state["candidate_macro"]), Path(state["candidate_execution"]), 12)
                    state["heldout_report"] = str((cycle_dir(root, state) / "heldout_12" / "joint_audit_report.json").resolve())
                    state["promotion"] = promote_components(state, heldout)
                    # Only a genuinely near-target 12-seed result spends the
                    # 40-seed confirmation budget.
                    candidate = rows_by_combination(heldout)["M1_E1"]
                    if float(candidate["mean_score"]) >= 120000 and float(candidate["p10_score"]) >= 120000:
                        confirmation = audit(root, state, Path(state["candidate_macro"]), Path(state["candidate_execution"]), 40)
                        state["confirmation_report"] = str((cycle_dir(root, state) / "heldout_40" / "joint_audit_report.json").resolve())
                        if is_stable_120k(confirmation):
                            write_json(root / "120k_alert.json", {"schema": "real_stable_120k_v1", "report": confirmation, "candidate_macro": state["candidate_macro"], "candidate_execution": state["candidate_execution"]})
                            state.update({"status": "stopped", "stop_reason": "stable_real_120k"}); checkpoint(root, state); break
                state["stage"] = "review_cycle"; checkpoint(root, state)
            if state["stage"] == "review_cycle":
                report = read_json(Path(state["audit_report"]))
                decision = review(root, state, report)
                state["next_layer"] = decision["next_layer"]
                state["completed"].append({"outer_iteration": state["outer_iteration"], "audit_report": state["audit_report"], "llm_review": str((cycle_dir(root, state) / "llm_review.json").resolve()), "next_layer": state["next_layer"]})
                state["outer_iteration"] += 1; state["stage"] = "select_change"
                state.pop("candidate_macro", None); state.pop("candidate_execution", None); checkpoint(root, state)
        except Exception as exc:
            state.update({"status": "paused", "stop_reason": f"safe_pause:{type(exc).__name__}"})
            event(state, "safe_pause", message=str(exc)); checkpoint(root, state)
    if state["status"] == "running" and int(state["outer_iteration"]) >= args.max_outer_cycles:
        state.update({"status": "stopped", "stop_reason": "research_period_completed"}); checkpoint(root, state)
    print(json.dumps({"status": state["status"], "stage": state["stage"], "reason": state["stop_reason"], "state": str(state_path)}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed-panels", type=Path, default=DEFAULT_PANELS)
    parser.add_argument("--execution", type=Path, default=DEFAULT_EXECUTION)
    parser.add_argument("--macro-cycles", type=int, default=5); parser.add_argument("--execution-cycles", type=int, default=5)
    parser.add_argument("--macro-population", type=int, default=64); parser.add_argument("--execution-population", type=int, default=48)
    parser.add_argument("--seeds", type=int, default=2); parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--max-outer-cycles", type=int, default=20)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if min(args.macro_cycles, args.execution_cycles, args.macro_population, args.execution_population, args.seeds, args.workers) < 1:
        parser.error("cycle, population, seed and worker values must be positive")
    root = args.output_dir.resolve(); root.mkdir(parents=True, exist_ok=True)
    survivors = active_child_processes(root)
    if survivors:
        raise RuntimeError(
            "rollout subprocesses still own this output directory; refusing a duplicate resume:\\n"
            + "\\n".join(survivors)
        )
    with controller_lock(root):
        return run_controller(args, root)


if __name__ == "__main__":
    raise SystemExit(main())
