"""Data inventory: scan local datasets and replay archives, report coverage.

Answers "what data do we actually have" without opening every file fully:
row counts come from sidecar metadata when present, otherwise from a streaming
line count. Group coverage (seed / opponent / seat / Town) is sampled from
row keys when the sidecar lacks it.

Output: a JSON report plus a compact Markdown table on stdout.
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DATASET_DIR = PROJECT_ROOT / "runs" / "datasets"
REPLAY_DIR = PROJECT_ROOT / "runs" / "replays"
REPORT_DIR = PROJECT_ROOT / "reports"


def display_path(path: Path) -> str:
    """Project-relative path when possible, bare filename otherwise."""

    try:
        return str(path.resolve().relative_to(PROJECT_ROOT.resolve()))
    except ValueError:
        return path.name


def _sidecar(path: Path) -> dict:
    for suffix in (".metadata.json", ".manifest.json"):
        candidate = path.with_suffix(path.suffix + suffix)
        if candidate.exists():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
    return {}


def scan_dataset(path: Path) -> dict:
    meta = _sidecar(path)
    entry = {
        "file": display_path(path),
        "bytes": path.stat().st_size,
        "rows": meta.get("rows"),
        "label_semantics": meta.get("label_semantics", "observational"),
        "environment_version": meta.get("environment_version", "unknown"),
        "opponents": set(meta.get("opponents", [])),
        "seeds": set(),
        "seats": set(),
        "partitions": dict(
            meta.get("strict_partition_counts", {})),
    }
    seed_count = meta.get("seed_count")
    start_seed = meta.get("start_seed")
    if isinstance(seed_count, int) and isinstance(start_seed, int):
        entry["seeds"] = set(range(start_seed, start_seed + seed_count))
    # stream row keys for coverage the sidecar does not know
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "seed" in row:
                entry["seeds"].add(row["seed"])
            if "seat" in row:
                entry["seats"].add(row["seat"])
            if "opponent" in row:
                entry["opponents"].add(row["opponent"])
            if entry["rows"] is None:
                entry["rows"] = 0
            if isinstance(entry["rows"], int) and meta.get("rows") is None:
                entry["rows"] += 1
    return entry


def scan_replays(directory: Path) -> dict:
    manifest = directory / "manifest.jsonl"
    entries = []
    if manifest.exists():
        with manifest.open("r", encoding="utf-8") as handle:
            entries = [json.loads(line) for line in handle if line.strip()]
    return {
        "files": len(list(directory.glob("*.json.gz"))),
        "manifest_entries": len(entries),
        "opponents": sorted({e.get("opponent", "?") for e in entries}),
        "seeds": sorted({e.get("seed", -1) for e in entries}),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    datasets = []
    for path in sorted(DATASET_DIR.rglob("*.jsonl")):
        if path.name.endswith(".partial"):
            continue
        datasets.append(scan_dataset(path))

    report = {
        "created_at": datetime.now().astimezone().isoformat(
            timespec="seconds"),
        "datasets": [
            {
                **entry,
                "opponents": sorted(entry["opponents"]),
                "seeds": sorted(entry["seeds"]),
                "seats": sorted(entry["seats"]),
            }
            for entry in datasets
        ],
        "replays": scan_replays(REPLAY_DIR) if REPLAY_DIR.exists() else {
            "files": 0, "manifest_entries": 0, "opponents": [], "seeds": [],
        },
    }

    print("| dataset | rows | semantics | opponents | seeds | seats |")
    print("|---|---:|---|---|---|---|")
    for entry in report["datasets"]:
        print(
            f"| {Path(entry['file']).name} | {entry['rows']} "
            f"| {entry['label_semantics']} | {len(entry['opponents'])} "
            f"| {len(entry['seeds'])} | {len(entry['seats'])} |"
        )
    replays = report["replays"]
    print(
        f"\nreplays: {replays['files']} files, "
        f"{replays['manifest_entries']} manifest entries, "
        f"opponents={replays['opponents']}, seeds={replays['seeds']}"
    )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        print(f"Report saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
