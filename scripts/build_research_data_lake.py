"""Create a derived, immutable-friendly cross-cycle research data snapshot.

It never edits labels written by the active optimization loop.  Re-running the
command replaces only the derived snapshot, so it is safe while a cycle is
still collecting: incomplete cycles are flagged in the manifest rather than
silently represented as complete evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.research_data import (
    build_dataset_manifest,
    canonical_episode,
    canonical_episode_to_trajectory,
)


LABEL_NAMES = {
    "macro_r1_labels.jsonl",
    "macro_r2_labels.jsonl",
    "execution_r1_labels.jsonl",
    "execution_r2_labels.jsonl",
    # The joint V4 collector writes each subset's evidence as ``labels.jsonl``
    # (e.g. runs/optimization_agent_v4/smoke/labels.jsonl).  Without this name
    # the research lake would silently ignore all V4 day-level evidence.
    "labels.jsonl",
}


def _read_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"invalid JSON at {path}:{line_number}") from error
        if not isinstance(row, dict):
            raise ValueError(f"non-object JSON row at {path}:{line_number}")
        rows.append(row)
    return rows


def _hash_file(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cycle_metadata(directory: Path) -> tuple[str, str | None, str | None, bool]:
    state_path = directory / "cycle_state.json"
    manifest_path = directory / "cycle_manifest.json"
    if not state_path.exists():
        state_path = directory / "execution_cycle_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    cycle_id = str(state.get("cycle_id", directory.name))
    complete = str(state.get("status", "unknown")) == "completed"
    manifest_hash = _hash_file(manifest_path)
    compiler_version = None
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        compiler_version = manifest.get("strategy_compiler_version")
    return cycle_id, manifest_hash, compiler_version, complete


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("runs_root", type=Path, help="e.g. runs/optimization_agent_live_20260901")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--include-incomplete", action="store_true")
    args = parser.parse_args()

    if not args.runs_root.is_dir():
        raise ValueError(f"runs root is not a directory: {args.runs_root}")
    episodes: list[dict] = []
    incomplete_cycles: list[str] = []
    source_files: list[str] = []
    for directory in sorted(path for path in args.runs_root.iterdir() if path.is_dir()):
        # New execution V3.1 cycles emit one label file per frozen macro panel.
        # Restricting the builder to the legacy four names would make valid,
        # already-flushed evidence invisible to the research data lake.
        labels = sorted(
            path for path in directory.iterdir()
            if path.name in LABEL_NAMES or path.name.endswith("_labels.jsonl")
        )
        if not labels:
            continue
        cycle_id, manifest_hash, code_version, complete = _cycle_metadata(directory)
        if not complete:
            incomplete_cycles.append(cycle_id)
            if not args.include_incomplete:
                continue
        for label_path in labels:
            for row in _read_jsonl(label_path):
                episodes.append(canonical_episode(
                    row,
                    cycle_id=cycle_id,
                    label_path=label_path.resolve(),
                    manifest_hash=manifest_hash,
                    code_version=code_version,
                ))
            source_files.append(str(label_path.resolve()))
    uids = [row["episode_uid"] for row in episodes]
    if len(uids) != len(set(uids)):
        raise ValueError("canonical episode uid collision; refusing to build ambiguous dataset")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    episode_path = args.output_dir / "episodes.jsonl"
    with episode_path.open("w", encoding="utf-8") as stream:
        for row in episodes:
            stream.write(json.dumps(row, sort_keys=True) + "\n")
    # Expand day-level trajectory records from episodes that carried them (the
    # joint V4 collector).  These are the rows a long-horizon / sequence
    # ablation model consumes; episodes without a trajectory emit no rows.
    trajectory_path = args.output_dir / "daily_trajectory.jsonl"
    trajectory_episode_uids: set[str] = set()
    with trajectory_path.open("w", encoding="utf-8") as stream:
        for row in episodes:
            records = canonical_episode_to_trajectory(row)
            if records:
                trajectory_episode_uids.add(str(row["episode_uid"]))
                for record in records:
                    stream.write(json.dumps(record, sort_keys=True) + "\n")
    manifest = build_dataset_manifest(episodes, source_root=args.runs_root.resolve())
    manifest.update({
        "source_files": source_files,
        "incomplete_cycles_excluded": sorted(incomplete_cycles),
        "include_incomplete": bool(args.include_incomplete),
        "trajectory_records": trajectory_path.stat().st_size
        if trajectory_path.exists() else 0,
        "episodes_with_trajectory": len(trajectory_episode_uids),
    })
    manifest_path = args.output_dir / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({
        "episodes": len(episodes),
        "episodes_with_trajectory": len(trajectory_episode_uids),
        "output": str(args.output_dir.resolve()),
        "incomplete_cycles_excluded": sorted(incomplete_cycles),
    }))


if __name__ == "__main__":
    main()
