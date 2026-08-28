"""Gate 3: non-neural selector baselines on counterfactual candidate labels.

Reads a counterfactual JSONL produced by
scripts/generate_counterfactual_dataset.py and answers:

1. How much regret does the current analytical selector (argmax total_score)
   have against the per-decision-point oracle?
2. Do named simple selectors (constant baseline_v5, analytic-only,
   rollout-only, uniform-random expectation, ridge ranker) beat it?

Every selector is evaluated on identical decision points. The ridge ranker is
trained only on strict-train rows and evaluated per partition; with a small
smoke batch some partitions may be empty, which is reported instead of hidden.
"""

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def decision_key(row: dict) -> tuple:
    return (row["seed"], row["opponent"], row["seat"], row["day"])


def feature_vector(row: dict, feature_names: list[str]) -> list[float]:
    state = row["state"]
    candidate = row["candidate"]
    own = state["own"]
    opponent = state["opponent"]
    tiles = own.get("tile_counts", {})
    opponent_tiles = opponent.get("tile_counts", {})
    values = {
        "day": float(state["day"]),
        "own_money": float(own["money"]),
        "own_hands": float(own["hands"]),
        "own_hires_today": float(own["hires_today"]),
        "own_quadrants": float(len(own["unlocked_quadrants"])),
        "own_empty_tiles": float(tiles.get("EMPTY", 0)),
        "own_plants": float(tiles.get("PLANT", 0)),
        "own_weeds": float(tiles.get("WEED", 0)),
        "opponent_money": float(opponent["money"]),
        "opponent_hands": float(opponent["hands"]),
        "opponent_plants": float(opponent_tiles.get("PLANT", 0)),
        "shed_units": float(sum(state.get("shed", {}).values())),
        "seed_units": float(sum(state.get("seeds", {}).values())),
        "town_shop_count": float(len(state.get("town_shops", []))),
        "analytic_score": float(candidate["analytic_score"]),
        "rollout_score": float(candidate["rollout_score"]),
        "total_score": float(candidate["total_score"]),
    }
    for product, price in state.get("market_prices", {}).items():
        values[f"price_{product}"] = float(price)
    for product, inventory in state.get("market_inventory", {}).items():
        values[f"inventory_{product}"] = float(inventory)
    return [values.get(name, 0.0) for name in feature_names]


def collect_feature_names(rows: list[dict]) -> list[str]:
    names = set()
    for row in rows:
        names.update(f"price_{p}" for p in row["state"].get("market_prices", {}))
        names.update(
            f"inventory_{p}" for p in row["state"].get("market_inventory", {})
        )
    fixed = [
        "day", "own_money", "own_hands", "own_hires_today", "own_quadrants",
        "own_empty_tiles", "own_plants", "own_weeds",
        "opponent_money", "opponent_hands", "opponent_plants",
        "shed_units", "seed_units", "town_shop_count",
        "analytic_score", "rollout_score", "total_score",
    ]
    return fixed + sorted(names)


def fit_ridge(rows: list[dict], feature_names: list[str], lam: float = 1.0):
    X = np.array([feature_vector(r, feature_names) for r in rows])
    y = np.array([r["counterfactual_return_from_state"] for r in rows])
    mean = X.mean(axis=0)
    std = X.std(axis=0)
    std[std == 0.0] = 1.0
    Xs = (X - mean) / std
    gram = Xs.T @ Xs + lam * np.eye(Xs.shape[1])
    weights = np.linalg.solve(gram, Xs.T @ y)
    return {"weights": weights, "mean": mean, "std": std}


def predict_ridge(model, row: dict, feature_names: list[str]) -> float:
    x = (np.array(feature_vector(row, feature_names)) - model["mean"]) / model["std"]
    return float(x @ model["weights"])


def percentile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    return float(np.percentile(np.array(values), q))


def summarize(returns: list[float], wins: list[int],
              regrets: list[float]) -> dict:
    ordered = sorted(returns)
    tail = ordered[: max(1, len(ordered) // 5)]
    return {
        "decision_points": len(returns),
        "mean_return": float(np.mean(returns)) if returns else float("nan"),
        "p10_return": percentile(returns, 10),
        "worst_20pct_mean": float(np.mean(tail)) if tail else float("nan"),
        "win_rate": float(np.mean(wins)) if wins else float("nan"),
        "mean_regret_vs_oracle": float(np.mean(regrets))
        if regrets else float("nan"),
    }


def evaluate_selector(name, pick, groups: dict[tuple, list[dict]]) -> dict:
    returns, wins, regrets = [], [], []
    for rows in groups.values():
        chosen = pick(rows)
        oracle = max(r["counterfactual_return_from_state"] for r in rows)
        returns.append(chosen["counterfactual_return_from_state"])
        wins.append(1 if chosen["counterfactual_outcome"] == "win" else 0)
        regrets.append(oracle - chosen["counterfactual_return_from_state"])
    result = summarize(returns, wins, regrets)
    result["selector"] = name
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--ridge-lambda", type=float, default=1.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in args.dataset.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not rows:
        parser.error("dataset is empty")

    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        groups[decision_key(row)].append(row)

    feature_names = collect_feature_names(rows)
    train_rows = [r for r in rows if r["strict_partition"] == "train"]

    def pick_total(candidates):
        return max(candidates, key=lambda r: r["candidate"]["total_score"])

    def pick_analytic(candidates):
        return max(candidates, key=lambda r: r["candidate"]["analytic_score"])

    def pick_rollout(candidates):
        return max(candidates, key=lambda r: r["candidate"]["rollout_score"])

    def pick_constant(candidates):
        return next(
            r for r in candidates if r["candidate"]["name"] == "baseline_v5"
        )

    def pick_oracle(candidates):
        return max(
            candidates, key=lambda r: r["counterfactual_return_from_state"]
        )

    ridge = fit_ridge(train_rows, feature_names, args.ridge_lambda) \
        if train_rows else None

    started = time.perf_counter()
    if ridge is not None:
        for row in rows:
            predict_ridge(ridge, row, feature_names)
    ridge_ms_per_row = (
        (time.perf_counter() - started) / len(rows) * 1000
        if ridge is not None else None
    )

    def pick_ridge(candidates):
        return max(
            candidates,
            key=lambda r: predict_ridge(ridge, r, feature_names),
        )

    selectors = {
        "oracle_upper_bound": pick_oracle,
        "current_total_score": pick_total,
        "analytic_only": pick_analytic,
        "rollout_only": pick_rollout,
        "constant_baseline_v5": pick_constant,
    }
    if ridge is not None:
        selectors["ridge_ranker"] = pick_ridge

    partitions = sorted({r["strict_partition"] for r in rows})
    report = {
        "dataset": str(args.dataset),
        "rows": len(rows),
        "decision_points": len(groups),
        "feature_count": len(feature_names),
        "ridge_train_rows": len(train_rows),
        "ridge_inference_ms_per_row": ridge_ms_per_row,
        "warning": (
            "smoke-sized batch; treat all differences as pipeline checks, "
            "not evidence of generalization"
        ),
        "partitions": {},
    }
    for partition in partitions:
        part_groups = {
            key: [r for r in group if r["strict_partition"] == partition]
            for key, group in groups.items()
        }
        part_groups = {key: g for key, g in part_groups.items() if g}
        # uniform-random expectation is computed analytically
        random_returns = [
            float(np.mean([r["counterfactual_return_from_state"]
                           for r in group]))
            for group in part_groups.values()
        ]
        random_wins = [
            float(np.mean([1 if r["counterfactual_outcome"] == "win" else 0
                           for r in group]))
            for group in part_groups.values()
        ]
        random_regret = [
            max(r["counterfactual_return_from_state"] for r in group)
            - float(np.mean([r["counterfactual_return_from_state"]
                             for r in group]))
            for group in part_groups.values()
        ]
        section = {}
        for name, pick in selectors.items():
            section[name] = evaluate_selector(name, pick, part_groups)
        uniform = summarize(random_returns, random_wins, random_regret)
        uniform["selector"] = "uniform_random_expectation"
        section[uniform["selector"]] = uniform
        report["partitions"][partition] = section

    text = json.dumps(report, indent=2, sort_keys=True)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"Report saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
