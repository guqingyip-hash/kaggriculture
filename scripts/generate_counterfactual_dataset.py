"""Generate counterfactual candidate-level labels via environment restore.

For every hour-0 decision point in a recorded episode, each candidate plan is
rolled out to episode end from the restored state under the matched seed
(commit semantics: the plan is executed for all remaining days without
re-selection). The result is a per-candidate label — the quantity the
observational dataset in scripts/generate_dataset.py cannot provide.

Counterfactual labels are matched-randomness-exact only for deterministic
opponents; the built-in "random" agent resamples its own actions per branch.
"""

import argparse
import importlib.metadata
import json
import sys
from datetime import datetime
from pathlib import Path

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.counterfactual import (
    counterfactual_labels,
    pure_steps,
    snapshot_memory,
)
from farm_agent.dataset import partition_axes, serialize_candidate
from farm_agent.optimization import optimization_decision
from farm_agent.telemetry import action_features, observation_features, town_signature
from scripts.evaluate import MODERN_OPPONENTS, RUNS_DIR, resolve_opponents


def run_episode(opponent_name: str, opponent, seed: int, seat: int,
                decision_days: set[int] | None, episode_steps: int = 720,
                intervention_steps: int | None = None):
    decisions = []

    def candidate(obs):
        action, selected, plans, state = optimization_decision(obs)
        if int(obs.get("hour", 0)) == 0 and (
            decision_days is None or state.day in decision_days
        ):
            decisions.append({
                "state": observation_features(obs),
                "plans": plans,
                "selected_plan": selected.name,
                "action": action_features(action),
                "memory": snapshot_memory(state.player),
            })
        return action

    env = make(
        "kaggriculture",
        configuration={"episodeSteps": episode_steps, "seed": seed},
        debug=False,
    )
    env.run([candidate, opponent] if seat == 0 else [opponent, candidate])
    final = env.steps[-1]
    own_score = float(final[seat].reward or 0.0)
    opponent_score = float(final[1 - seat].reward or 0.0)
    signature = town_signature(final[seat].observation)
    partitions = partition_axes(
        seed=seed, opponent=opponent_name, town_signature=signature
    )
    outcome = (
        "win" if own_score > opponent_score
        else "loss" if own_score < opponent_score
        else "tie"
    )
    episode_meta = {
        "environment_version": importlib.metadata.version(
            "kaggle-environments"
        ),
        "seed": seed,
        "seat": seat,
        "opponent": opponent_name,
        "final_town_signature": signature,
        "realized_final_score": own_score,
        "realized_opponent_score": opponent_score,
        "realized_outcome": outcome,
        **partitions,
    }
    rows = []
    for decision in decisions:
        day = int(decision["state"]["day"])
        fork = day * 24
        labels = counterfactual_labels(
            plans=decision["plans"],
            steps=pure_steps(env, fork + 1),
            seed=env.info["seed"],
            configuration=dict(env.configuration),
            opponent=opponent,
            seat=seat,
            player=seat,
            memory_snapshot=decision["memory"],
            intervention_steps=intervention_steps,
        )
        for plan in decision["plans"]:
            label = labels[plan.name]
            rows.append({
                **episode_meta,
                "day": day,
                "state": decision["state"],
                "candidate": serialize_candidate(plan),
                "is_selected": plan.name == decision["selected_plan"],
                "label_semantics": (
                    "commit_plan_to_episode_end"
                    if intervention_steps is None
                    else f"intervene_{intervention_steps}_steps_then_replan"
                ),
                "money_at_decision": decision["state"]["own"]["money"],
                "counterfactual_return_from_state": (
                    label["counterfactual_final_score"]
                    - decision["state"]["own"]["money"]
                ),
                **label,
                "selected_plan_fidelity_gap": (
                    label["counterfactual_final_score"] - own_score
                    if plan.name == decision["selected_plan"] else None
                ),
            })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--opponents", nargs="+", default=list(MODERN_OPPONENTS)
    )
    parser.add_argument(
        "--intervention-steps", type=int, default=None,
        help=("force each candidate for this many steps then resume the "
              "promoted selector; omit for commit-to-terminal labels"),
    )
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=25000)
    parser.add_argument(
        "--episode-steps", type=int, default=720,
        help="episode length; values below 720 are for smoke tests only",
    )
    parser.add_argument(
        "--decision-days", type=str, default=None,
        help="comma-separated days to label; default labels every day",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    if args.intervention_steps is not None and args.intervention_steps < 1:
        parser.error("--intervention-steps must be positive")

    decision_days = (
        {int(day) for day in args.decision_days.split(",")}
        if args.decision_days else None
    )
    opponents = resolve_opponents(args.opponents, RUNS_DIR / "opponents")
    rows = []
    for opponent_name, opponent in opponents:
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                episode_rows = run_episode(
                    opponent_name, opponent, seed, seat, decision_days,
                    episode_steps=args.episode_steps,
                    intervention_steps=args.intervention_steps,
                )
                rows.extend(episode_rows)
                print(
                    f"completed opponent={opponent_name} seed={seed} "
                    f"seat={seat} rows={len(episode_rows)}"
                )

    output = args.output or (
        RUNS_DIR / "datasets"
        / f"counterfactual_{args.start_seed}_{args.seeds}.jsonl"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    metadata = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "schema_version": 1,
        "label_semantics": (
            "commit_plan_to_episode_end"
            if args.intervention_steps is None
            else f"intervene_{args.intervention_steps}_steps_then_replan"
        ),
        "intervention_steps": args.intervention_steps,
        "environment_version": importlib.metadata.version(
            "kaggle-environments"
        ),
        "rows": len(rows),
        "opponents": args.opponents,
        "start_seed": args.start_seed,
        "seed_count": args.seeds,
        "episode_steps": args.episode_steps,
        "decision_days": sorted(decision_days) if decision_days else "all",
        "crn_caveat": (
            "weed draws scale with empty-tile count; divergent branches may "
            "desync later weed/shop draws"
        ),
    }
    metadata_path = output.with_suffix(output.suffix + ".metadata.json")
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2))
    print(f"Dataset saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
