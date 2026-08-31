"""Wait for Stage B completion, then launch the user-authorized 4,000-game Stage C."""

import argparse, subprocess, sys, time
from pathlib import Path

PROJECT_ROOT=Path(__file__).resolve().parents[1]

def line_count(path: Path) -> int:
    return sum(1 for line in path.open(encoding="utf-8") if line.strip()) if path.exists() else 0

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--stage-b-labels",type=Path,required=True); parser.add_argument("--expected-stage-b-games",type=int,default=400); parser.add_argument("--poll-seconds",type=int,default=60); args=parser.parse_args()
    population=PROJECT_ROOT/"runs"/"unified_pipeline"/"stage_b_population_39200.json"
    stage_c=PROJECT_ROOT/"runs"/"unified_pipeline"/"stage_c_population_39400.json"
    labels=PROJECT_ROOT/"runs"/"unified_pipeline"/"labels_stage_c_39400.jsonl"
    frozen=PROJECT_ROOT/"runs"/"frozen_agents"/"optimization_v5_20260828"/"main.py"
    while line_count(args.stage_b_labels) < args.expected_stage_b_games:
        print(f"waiting_for_stage_b completed={line_count(args.stage_b_labels)}/{args.expected_stage_b_games}",flush=True); time.sleep(args.poll_seconds)
    if not stage_c.exists():
        subprocess.run([sys.executable,"scripts/build_stage_c_population.py",str(population),str(args.stage_b_labels),"--size","1000","--seed","39400","--output",str(stage_c)],cwd=PROJECT_ROOT,check=True)
    # Exploration: 1,000 strategies x 2 opponents x 2 seeds x one balanced
    # seat = 4,000 games. Four-opponent double-seat evaluation is reserved
    # for the small final candidate set selected from this corpus.
    command=[sys.executable,"scripts/collect_unified_rollouts.py",str(stage_c),"--opponents",str(frozen),"modern_global_v5","--seeds","2","--start-seed","39400","--output",str(labels),"--single-balanced-seat","--resume"]
    print("starting_stage_c expected_games=4000",flush=True)
    subprocess.run(command,cwd=PROJECT_ROOT,check=True)

if __name__=="__main__": main()
