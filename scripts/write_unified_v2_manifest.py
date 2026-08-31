"""Write the immutable manifest required before a long V2 collection run."""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--population", type=Path, required=True)
    parser.add_argument("--opponents", nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--single-balanced-seat", action="store_true")
    args = parser.parse_args()
    payload = json.loads(args.population.read_text(encoding="utf-8"))
    expected = len(payload["rows"]) * len(args.opponents) * args.seeds
    if not args.single_balanced_seat:
        expected *= 2
    manifest = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "policy_schema_version": payload.get("policy_schema_version"),
        "population": str(args.population.resolve()),
        "population_sha256": digest(args.population),
        "population_size": len(payload["rows"]),
        "opponents": args.opponents,
        "seeds_per_opponent": args.seeds,
        "seat_mode": "single_balanced" if args.single_balanced_seat else "dual",
        "expected_episodes": expected,
        "label_semantics": "real Kaggriculture terminal score difference",
        "acceptance_gates": {
            "agent_error_turns_total": 0,
            "exact_expected_episode_count": expected,
            "schema_homogeneous": True,
            "source_arm_present": True,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
