"""Resume the validated V4 chain with a 6,000-episode power-safe budget.

The original controller was launched for 2,000 policies x four seeds.  This
continuation preserves the completed V3 models and the in-flight 20-policy
held-out revalidation, then selects 2,000 policies x three seeds.  It never
overwrites an existing downstream artifact and stops on every quality gate.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs/compiled_own_score"
MODELS = ROOT / "runs/models"
LOG = ROOT / "runs/automation/v4_6000_after_revalidation_47000.jsonl"
EXPECTED_REVALIDATION = 20 * 12
V4_POLICIES = 2000
V4_SEEDS = 3
EXPECTED_LONG = V4_POLICIES * V4_SEEDS


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def event(name: str, **details: object) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"time": now(), "event": name, **details}, sort_keys=True) + "\n")


def rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def require_clean(path: Path, expected: int) -> list[dict]:
    records = rows(path)
    if len(records) != expected:
        raise RuntimeError(f"{path.name}: {len(records)} rows, expected {expected}")
    errors = sum(int(record.get("agent_error_turns", 0)) for record in records)
    if errors:
        raise RuntimeError(f"{path.name}: {errors} agent error turns")
    return records


def wait_for_revalidation(path: Path) -> None:
    while True:
        records = rows(path)
        errors = sum(int(record.get("agent_error_turns", 0)) for record in records)
        event("revalidation_poll", rows=len(records), expected=EXPECTED_REVALIDATION, errors=errors)
        if len(records) == EXPECTED_REVALIDATION:
            require_clean(path, EXPECTED_REVALIDATION)
            return
        if len(records) > EXPECTED_REVALIDATION or errors:
            raise RuntimeError("revalidation quality gate failed")
        time.sleep(30)


def run(*arguments: str) -> None:
    event("command_start", arguments=list(arguments))
    completed = subprocess.run(
        [sys.executable, *arguments], cwd=ROOT, text=True, capture_output=True
    )
    event(
        "command_end", returncode=completed.returncode,
        stdout_tail=completed.stdout[-2000:], stderr_tail=completed.stderr[-2000:],
    )
    if completed.returncode:
        raise RuntimeError(f"command failed: {' '.join(arguments)}")


def main() -> None:
    revalidation_labels = RUN / "v4_revalidation_labels_47000.jsonl"
    revalidation_dataset = RUN / "v4_revalidation_aggregate_47000.json"
    population = RUN / "v4_eto_population_47000.json"
    smoke = RUN / "v4_smoke_labels_47000.jsonl"
    manifest = RUN / "v4_long_manifest_47000.json"
    long_labels = RUN / "v4_long_labels_47000.jsonl"
    ensemble = MODELS / "compiled_own_score_ensemble_43000_44000_46000.json"
    for path in (population, smoke, manifest, long_labels):
        if path.exists():
            raise RuntimeError(f"refusing to overwrite existing artifact: {path}")
    try:
        event("continuation_started", v4_policies=V4_POLICIES, v4_seeds=V4_SEEDS,
              expected_long=EXPECTED_LONG)
        wait_for_revalidation(revalidation_labels)
        event("revalidation_gate_passed")
        if revalidation_dataset.exists():
            payload = json.loads(revalidation_dataset.read_text(encoding="utf-8"))
            if int(payload.get("genome_count", 0)) != 20 or int(payload.get("rollout_count", 0)) != 240:
                raise RuntimeError("existing revalidation aggregate failed its 20-policy/240-rollout gate")
            event("revalidation_aggregate_reused", path=str(revalidation_dataset))
        else:
            run("scripts/build_compiled_own_score_dataset.py", str(revalidation_labels),
                "--expected-seeds", "12", "--output", str(revalidation_dataset))
        run("scripts/build_v3_uncertainty_eto_population.py", str(revalidation_dataset),
            str(ensemble), "--candidate-count", "15000", "--selected-count",
            str(V4_POLICIES), "--seed", "47000", "--output", str(population))
        run("scripts/collect_compiled_own_score.py", str(population), "--limit", "10",
            "--seeds", "2", "--start-seed", "47000", "--output", str(smoke))
        require_clean(smoke, 20)
        event("smoke_gate_passed")
        run("scripts/write_compiled_own_score_manifest.py", "--population", str(population),
            "--seeds", str(V4_SEEDS), "--start-seed", "47000", "--executor",
            "E2_transport_chain", "--output", str(manifest))
        run("scripts/collect_compiled_own_score.py", str(population), "--seeds",
            str(V4_SEEDS), "--start-seed", "47000", "--output", str(long_labels))
        require_clean(long_labels, EXPECTED_LONG)
        event("v4_6000_completed", labels=str(long_labels))
    except Exception as error:
        event("continuation_failed", error=str(error))
        raise


if __name__ == "__main__":
    main()
