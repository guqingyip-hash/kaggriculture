"""Train regression + win-classification + pairwise-ranking artifacts."""

import argparse, json, sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from farm_agent.unified_surrogate import fit_bundle

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.labels.read_text(encoding="utf-8").splitlines() if line.strip()]
    model = fit_bundle(rows)
    model["created_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    model["source_labels"] = args.labels.name
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(model, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "labels": len(rows), "models": ["regression", "classifier", "ranker"]}, indent=2))
if __name__ == "__main__": main()
