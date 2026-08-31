"""Poll a cycle's rollout labels for an early 120k discovery alert."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
import time


def _read_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _scan_labels(output_dir: Path, threshold: float) -> dict | None:
    for label_path in sorted(output_dir.glob("*_labels.jsonl")):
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
            score = float(row.get("final_score", row.get("score", row.get("own_score", 0.0))))
            if score >= threshold:
                return {
                    "detected_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "threshold": threshold,
                    "score": score,
                    "label_file": str(label_path.resolve()),
                    "line": line_number,
                    "episode_id": row.get("episode_id"),
                    "genome_id": row.get("genome_id"),
                    "seed": row.get("seed"),
                    "opponent": row.get("opponent", row.get("environment_opponent")),
                    "seat": row.get("seat"),
                    "agent_error_turns": 0,
                }
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--threshold", type=float, default=120_000.0)
    parser.add_argument("--poll-seconds", type=float, default=60.0)
    parser.add_argument("--alert", type=Path)
    args = parser.parse_args()

    alert_path = args.alert or args.output_dir / "120k_alert.json"
    while True:
        alert = _scan_labels(args.output_dir, args.threshold)
        if alert is not None:
            alert_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = alert_path.with_suffix(alert_path.suffix + ".tmp")
            temporary.write_text(json.dumps(alert, indent=2), encoding="utf-8")
            temporary.replace(alert_path)
            print(json.dumps(alert, ensure_ascii=False), flush=True)
            return 0

        status = _read_state(args.state).get("status")
        if status in {"completed", "stopped", "paused"}:
            print(json.dumps({"status": status, "alert": None}), flush=True)
            return 0
        time.sleep(max(1.0, args.poll_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
