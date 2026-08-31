"""Scan structured reports and pause research after a >=120k candidate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.research_stop_gate import apply_candidate_stop_gate, ensure_research_control, is_paused


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=Path("docs/RESEARCH_STATE.json"))
    parser.add_argument("--reports-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()
    state = ensure_research_control(json.loads(args.state.read_text(encoding="utf-8")))
    if is_paused(state):
        print(json.dumps({"status": state["research_control"]["status"], "stop_event": state["research_control"].get("stop_event")}, indent=2))
        return
    scanned = 0
    for path in sorted(args.reports_dir.rglob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
            continue
        scanned += 1
        state, event = apply_candidate_stop_gate(state, report=payload, report_path=path)
        if event is not None:
            args.state.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
            print(json.dumps({"status": "paused_candidate_found", "scanned_reports": scanned, "stop_event": event}, indent=2, ensure_ascii=False))
            return
    args.state.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"status": "active", "scanned_reports": scanned, "threshold": state["research_control"]["candidate_discovery_score"]}, indent=2))


if __name__ == "__main__":
    main()
