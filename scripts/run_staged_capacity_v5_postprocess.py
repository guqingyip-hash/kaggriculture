"""Wait for a complete V5 collection, then aggregate and train version-isolated surrogates."""

from __future__ import annotations

import argparse, json, subprocess, sys, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.exists() else []

def main():
    p=argparse.ArgumentParser();p.add_argument("labels",type=Path);p.add_argument("--expected",type=int,required=True);p.add_argument("--aggregate",type=Path,required=True);p.add_argument("--model",type=Path,required=True);args=p.parse_args()
    while True:
        records=rows(args.labels);errors=sum(int(row.get("agent_error_turns",0)) for row in records)
        print(json.dumps({"event":"poll","rows":len(records),"expected":args.expected,"errors":errors}),flush=True)
        if errors or len(records)>args.expected: raise RuntimeError("V5 collection quality gate failed")
        if len(records)==args.expected: break
        time.sleep(30)
    subprocess.run([sys.executable,"scripts/aggregate_staged_capacity_v5.py",str(args.labels),"--expected-seeds","3","--output",str(args.aggregate)],cwd=ROOT,check=True)
    subprocess.run([sys.executable,"scripts/train_staged_capacity_v5_surrogates.py",str(args.aggregate),"--members","20","--output",str(args.model)],cwd=ROOT,check=True)

if __name__=="__main__": main()
