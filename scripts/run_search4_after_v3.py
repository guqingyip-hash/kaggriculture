"""Gate-controlled automation from completed V3 labels to a V4 long run.

It intentionally stops on any failed data-quality gate.  This is a research
orchestrator, not an unattended loop that is allowed to silently train on
partial or mixed data.
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def append_event(path: Path, event: str, **details: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"time": now(), "event": event, **details}, sort_keys=True) + "\n")


def label_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def wait_for_v3(path: Path, expected: int, poll_seconds: int, log: Path) -> list[dict]:
    while True:
        rows = label_rows(path)
        errors = sum(int(row.get("agent_error_turns", 0)) for row in rows)
        append_event(log, "v3_poll", rows=len(rows), expected=expected, agent_error_turns=errors)
        if len(rows) == expected:
            if errors:
                raise RuntimeError(f"V3 completed with {errors} agent error turns")
            return rows
        if len(rows) > expected:
            raise RuntimeError(f"V3 has {len(rows)} rows; expected exactly {expected}")
        time.sleep(poll_seconds)


def run(log: Path, *arguments: str) -> None:
    append_event(log, "command_start", arguments=list(arguments))
    completed = subprocess.run([sys.executable, *arguments], cwd=ROOT, text=True, capture_output=True)
    append_event(
        log,
        "command_end",
        returncode=completed.returncode,
        stdout_tail=completed.stdout[-2000:],
        stderr_tail=completed.stderr[-2000:],
    )
    if completed.returncode:
        raise RuntimeError(f"command failed: {' '.join(arguments)}")


def require_clean_labels(path: Path, expected: int) -> None:
    rows = label_rows(path)
    if len(rows) != expected:
        raise RuntimeError(f"{path.name}: {len(rows)} rows, expected {expected}")
    if any(int(row.get("agent_error_turns", 0)) for row in rows):
        raise RuntimeError(f"{path.name}: non-zero agent error turns")
    if len({row.get("executor_id") for row in rows}) != 1:
        raise RuntimeError(f"{path.name}: executor is not homogeneous")
    if len({row.get("environment_opponent") for row in rows}) != 1:
        raise RuntimeError(f"{path.name}: environment opponent is not homogeneous")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--poll-seconds", type=int, default=60)
    parser.add_argument("--v3-labels", type=Path, default=ROOT / "runs/compiled_own_score/v3_long_labels_46000.jsonl")
    parser.add_argument("--v3-expected", type=int, default=8000)
    parser.add_argument("--v4-policies", type=int, default=2000)
    parser.add_argument("--v4-seeds", type=int, default=4)
    parser.add_argument("--v4-start-seed", type=int, default=47000)
    parser.add_argument("--log", type=Path, default=ROOT / "runs/automation/search4_after_v3_46000.jsonl")
    args = parser.parse_args()
    if args.poll_seconds < 5:
        parser.error("poll-seconds must be at least 5")

    log = args.log.resolve()
    try:
        append_event(log, "automation_started", v3_labels=str(args.v3_labels.resolve()))
        wait_for_v3(args.v3_labels, args.v3_expected, args.poll_seconds, log)
        append_event(log, "v3_gate_passed")

        v3_dataset = ROOT / "runs/compiled_own_score/v3_aggregate_dataset_46000.json"
        combined = ROOT / "runs/compiled_own_score/combined_aggregate_dataset_43000_44000_46000.json"
        base_model = ROOT / "runs/models/compiled_own_score_surrogate_combined_43000_44000_46000.json"
        ensemble = ROOT / "runs/models/compiled_own_score_ensemble_43000_44000_46000.json"
        revalidation_population = ROOT / "runs/compiled_own_score/v4_revalidation_population_47000.json"
        revalidation_labels = ROOT / "runs/compiled_own_score/v4_revalidation_labels_47000.jsonl"
        revalidation_dataset = ROOT / "runs/compiled_own_score/v4_revalidation_aggregate_47000.json"
        v4_population = ROOT / "runs/compiled_own_score/v4_eto_population_47000.json"
        smoke_labels = ROOT / "runs/compiled_own_score/v4_smoke_labels_47000.jsonl"
        manifest = ROOT / "runs/compiled_own_score/v4_long_manifest_47000.json"
        long_labels = ROOT / "runs/compiled_own_score/v4_long_labels_47000.jsonl"

        for path in (v3_dataset, combined, base_model, ensemble, revalidation_population,
                     revalidation_labels, revalidation_dataset, v4_population, smoke_labels,
                     manifest, long_labels):
            if path.exists():
                raise RuntimeError(f"refusing to overwrite existing artifact: {path}")

        run(log, "scripts/build_compiled_own_score_dataset.py", str(args.v3_labels),
            "--expected-seeds", "4", "--output", str(v3_dataset))
        run(log, "scripts/build_compiled_own_score_dataset.py",
            str(ROOT / "runs/compiled_own_score/long_labels_43000.jsonl"),
            str(ROOT / "runs/compiled_own_score/round2_long_labels_44000.jsonl"),
            str(args.v3_labels), "--expected-seeds", "4", "--output", str(combined))
        run(log, "scripts/train_compiled_own_score_surrogates.py", str(combined), "--output", str(base_model))
        run(log, "scripts/train_compiled_own_score_ensemble.py", str(combined), "--members", "20", "--output", str(ensemble))

        run(log, "scripts/build_v3_revalidation_population.py", str(combined),
            "--count", "20", "--output", str(revalidation_population))
        run(log, "scripts/collect_compiled_own_score.py", str(revalidation_population),
            "--seeds", "12", "--start-seed", "47000", "--output", str(revalidation_labels))
        require_clean_labels(revalidation_labels, 240)
        run(log, "scripts/build_compiled_own_score_dataset.py", str(revalidation_labels),
            "--expected-seeds", "12", "--output", str(revalidation_dataset))

        run(log, "scripts/build_v3_uncertainty_eto_population.py", str(revalidation_dataset),
            str(ensemble), "--candidate-count", "15000", "--selected-count", str(args.v4_policies),
            "--seed", "47000", "--output", str(v4_population))
        run(log, "scripts/collect_compiled_own_score.py", str(v4_population),
            "--limit", "10", "--seeds", "2", "--start-seed", "47000", "--output", str(smoke_labels))
        require_clean_labels(smoke_labels, 20)

        run(log, "scripts/write_compiled_own_score_manifest.py", "--population", str(v4_population),
            "--seeds", str(args.v4_seeds), "--start-seed", str(args.v4_start_seed),
            "--executor", "E2_transport_chain", "--output", str(manifest))
        append_event(log, "v4_ready_for_long_run", manifest=str(manifest), labels=str(long_labels))
        run(log, "scripts/collect_compiled_own_score.py", str(v4_population),
            "--seeds", str(args.v4_seeds), "--start-seed", str(args.v4_start_seed),
            "--output", str(long_labels))
        require_clean_labels(long_labels, args.v4_policies * args.v4_seeds)
        append_event(log, "v4_completed", labels=str(long_labels))
    except Exception as error:
        append_event(log, "automation_failed", error=str(error))
        raise


if __name__ == "__main__":
    main()
