"""Write an immutable manifest for compiled-strategy own-score collection."""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.research_domain import ResearchDomainKey
from dataclasses import asdict


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--population", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=4)
    parser.add_argument("--start-seed", type=int, default=43000)
    parser.add_argument("--executor", default="E2_transport_chain")
    parser.add_argument("--environment-version", default="kaggle-environments-1.32.7")
    args = parser.parse_args()

    if args.seeds < 1:
        parser.error("--seeds must be at least 1")

    payload = json.loads(args.population.read_text(encoding="utf-8"))
    population_size = len(payload["rows"])
    expected_episodes = population_size * args.seeds
    domain = ResearchDomainKey(
        genome_schema="unified_v2",
        strategy_compiler_version="compiler_v1",
        execution_schema="execution_v1",
        executor_profile=args.executor,
        objective_version="own_cash_v1",
        environment_version=args.environment_version,
    )
    manifest = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "experiment_type": "compiled_strategy_own_score",
        "policy_schema_version": "compiled_v2_own_score",
        "population": str(args.population.resolve()),
        "population_sha256": sha256(args.population),
        "population_size": population_size,
        "seeds": list(range(args.start_seed, args.start_seed + args.seeds)),
        "environment_opponent": "pass",
        "executor_id": args.executor,
        "domain_key": asdict(domain),
        "domain_id": domain.domain_id,
        "expected_episodes": expected_episodes,
        "label_semantics": "own terminal cash only; no opponent margin or win-rate label",
        "strategy_semantics": "one compiled 30-day macro route per episode; no online arm switching",
        "acceptance_gates": {
            "agent_error_turns_total": 0,
            "exact_expected_episode_count": expected_episodes,
            "schema_homogeneous": True,
            "executor_homogeneous": True,
            "environment_opponent_homogeneous": True,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
