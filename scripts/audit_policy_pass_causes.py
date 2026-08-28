"""Run the current optimizer and classify every PASS against its chosen policy.

Unlike the older replay-only PASS audit, this wrapper sees the exact policy
selected at the decision point.  It remains analysis-only: returned actions
are exactly those from ``optimization_decision``.
"""

import argparse
import importlib.metadata
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.execution_diagnostics import assess_policy_pass
from farm_agent.optimization import OptimizationConfig, optimization_decision
from farm_agent.strategy import maintain_existing_crop_coverage
from scripts.evaluate import RUNS_DIR, resolve_opponents


def audited_agent(counter: Counter[str], config: OptimizationConfig):
    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        action, selected, _, state = optimization_decision(obs, config=config)
        unit_actions = [action.get("farmer", ["PASS"]), *(action.get("hands", []) or [])]
        for unit, unit_action in enumerate(unit_actions):
            operation = str(unit_action[0]) if isinstance(unit_action, list) and unit_action else "PASS"
            if operation != "PASS":
                continue
            position = state.positions[unit] if unit < len(state.positions) else (-1, -1)
            inventory = state.inventories[unit] if unit < len(state.inventories) else {}
            execution_policy = (
                maintain_existing_crop_coverage(selected.policy, state)
                if config.maintain_existing_crops else selected.policy
            )
            assessment = assess_policy_pass(
                obs, policy=execution_policy, unit=unit, position=position,
                inventory=inventory,
            )
            counter[assessment.category] += 1
            if assessment.category == "policy_excluded_visible_work":
                for kind in assessment.visible_work_kinds:
                    counter[f"excluded_kind:{kind}"] += 1
        return action
    return agent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--opponents", nargs="+", default=["frozen_notebook_v16_premium_market", "frozen_notebook_v17_market_storage"])
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=34200)
    parser.add_argument(
        "--maintain-existing-crops", action="store_true",
        help="Audit the isolated maintenance candidate rather than baseline.",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    episodes = []
    for opponent_name, opponent in resolve_opponents(args.opponents, RUNS_DIR / "opponents"):
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            for seat in (0, 1):
                causes: Counter[str] = Counter()
                env = make("kaggriculture", configuration={"episodeSteps": 720, "seed": seed}, debug=False)
                candidate = audited_agent(
                    causes,
                    OptimizationConfig(
                        maintain_existing_crops=args.maintain_existing_crops,
                    ),
                )
                env.run([candidate, opponent] if seat == 0 else [opponent, candidate])
                episodes.append({
                    "opponent": opponent_name, "seed": seed, "seat": seat,
                    "final_score": float(env.steps[-1][seat].reward or 0.0),
                    "pass_root_causes": dict(sorted(causes.items())),
                })
                print(f"pass-causes opponent={opponent_name} seed={seed} seat={seat} score={episodes[-1]['final_score']:.0f} causes={dict(causes)}")
    total: Counter[str] = Counter()
    for episode in episodes:
        total.update(episode["pass_root_causes"])
    report = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "environment_version": importlib.metadata.version("kaggle-environments"),
        "episodes": episodes,
        "maintain_existing_crops": args.maintain_existing_crops,
        "aggregate_pass_root_causes": dict(sorted(total.items())),
        "interpretation_caveat": "Global assignments are freshly reconstructed for diagnosis; persistent replay reservations are not inferred.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Report saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
