"""Create a reproducible manifest for the concrete V2 two-loop runner."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.dual_loop_orchestrator import CycleBudget, CycleManifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cycle-id", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--macro-r1", type=int, default=100)
    parser.add_argument("--macro-r2", type=int, default=30)
    parser.add_argument("--execution-r1", type=int, default=20)
    parser.add_argument("--execution-r2", type=int, default=20)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--start-seed", type=int, default=63000)
    parser.add_argument("--opponents", nargs="+", default=["pass", "random"])
    parser.add_argument("--dual-seat", action="store_true")
    parser.add_argument(
        "--workers", type=int, default=8,
        help="rollout worker processes used by the V2 collector",
    )
    parser.add_argument("--source-v1-labels", type=Path)
    args = parser.parse_args()
    if args.seeds < 2:
        parser.error("at least two seeds are required")
    if args.workers < 1:
        parser.error("workers must be positive")
    manifest = CycleManifest(
        cycle_id=args.cycle_id,
        outer_iteration=0,
        output_dir=str(args.output_dir),
        opponents=tuple(args.opponents),
        seeds=tuple(range(args.start_seed, args.start_seed + args.seeds)),
        seats=(0, 1) if args.dual_seat else (0,),
        budget=CycleBudget(
            macro_r1_candidates=args.macro_r1,
            macro_r2_candidates=args.macro_r2,
            execution_r1_candidates=args.execution_r1,
            execution_r2_candidates=args.execution_r2,
        ),
        parameters={
            "source_v1_labels": str(args.source_v1_labels.resolve()) if args.source_v1_labels else None,
            "rollout_workers": args.workers,
        },
    )
    output = args.output_dir / "cycle_manifest.json"
    manifest.write(output)
    print(output.resolve())


if __name__ == "__main__":
    main()
