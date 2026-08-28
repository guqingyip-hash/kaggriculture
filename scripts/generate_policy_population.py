"""Generate a reproducible, constrained EA population using the proxy score."""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from farm_agent.policy_search import SearchContext, ranked_population


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--population", type=int, default=400)
    parser.add_argument("--ea-seed", type=int, default=20260826)
    parser.add_argument("--day", type=int, default=0)
    parser.add_argument("--money", type=float, default=3000.0)
    parser.add_argument("--quadrants", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    context = SearchContext(day=args.day, money=args.money,
                            unlocked_quadrants=args.quadrants)
    ranked = ranked_population(args.population, ea_seed=args.ea_seed, context=context)
    rows = [{"rank": rank, "proxy_fitness": round(score, 4),
             "genome": asdict(genome)}
            for rank, (genome, score) in enumerate(ranked, start=1)]
    output = args.output or (PROJECT_ROOT / "runs" / "populations"
                             / f"mechanistic_population_{args.ea_seed}_{args.population}.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {"created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
               "kind": "mechanistic_proxy_prescreen_not_trained_surrogate",
               "ea_seed": args.ea_seed, "context": asdict(context),
               "population_size": args.population, "rows": rows}
    output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), "top": rows[:5]}, indent=2))


if __name__ == "__main__":
    main()
