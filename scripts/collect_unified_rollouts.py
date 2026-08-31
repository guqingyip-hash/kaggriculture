"""Resumable real-environment labels for the unified policy population."""

import argparse, hashlib, json, sys
from pathlib import Path
from typing import Any
from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from farm_agent.controller import agent_with_policy
from farm_agent.dataset import partition_axes
from farm_agent.unified_genome import unified_genome_from_dict, unified_policy
from scripts.evaluate import RUNS_DIR, resolve_opponents

def completed(path: Path) -> set[str]:
    if not path.exists(): return set()
    return {str(json.loads(line)["episode_id"]) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("population", type=Path)
    parser.add_argument("--opponents", nargs="+", required=True)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=38000)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--single-balanced-seat", action="store_true",
        help="evaluate one deterministic, population-balanced seat per genome/opponent/seed",
    )
    args = parser.parse_args()
    rows = json.loads(args.population.read_text(encoding="utf-8"))["rows"]
    if args.limit is not None: rows = rows[:args.limit]
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    done = completed(args.output) if args.resume else set()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if args.resume else "w"
    with args.output.open(mode, encoding="utf-8") as stream:
        for row in rows:
            genome_id, genome = int(row["genome_id"]), unified_genome_from_dict(row["genome"])
            source_arm = str(row.get("source_arm", "unspecified"))
            policy = unified_policy(genome)
            def candidate(obs: dict[str, Any]): return agent_with_policy(obs, policy)
            for opponent_name, opponent in opponents:
                for seed in range(args.start_seed, args.start_seed + args.seeds):
                    seat_values = (
                        (int(hashlib.sha256(
                            f"{genome_id}|{opponent_name}|{seed}".encode()
                        ).hexdigest()[:8], 16) % 2,)
                        if args.single_balanced_seat else (0, 1)
                    )
                    for seat in seat_values:
                        episode_id = f"g{genome_id}__{opponent_name}__s{seed}__seat{seat}"
                        if episode_id in done: continue
                        env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
                        env.run([candidate, opponent] if seat == 0 else [opponent, candidate])
                        own, rival = env.steps[-1][seat], env.steps[-1][1-seat]
                        errors = sum(bool(log[seat].get("stderr", "")) for log in env.logs if isinstance(log, list) and len(log) > seat)
                        score, other = float(own.reward or 0.0), float(rival.reward or 0.0)
                        record = {"episode_id": episode_id, "genome_id": genome_id, "genome": row["genome"], "source_arm": source_arm,
                                  "opponent": opponent_name, "seed": seed, "seat": seat,
                                  "final_score": score, "opponent_score": other, "score_difference": score-other,
                                  "outcome": "win" if score > other else "loss" if score < other else "tie",
                                  "agent_error_turns": errors,
                                  **partition_axes(seed=seed, opponent=opponent_name, town_signature="unknown_at_opening")}
                        stream.write(json.dumps(record, sort_keys=True) + "\n"); stream.flush()
                        print(json.dumps({"episode_id": episode_id, "score_difference": score-other, "errors": errors}))
    print(f"Labels saved to: {args.output.resolve()}")
if __name__ == "__main__": main()
