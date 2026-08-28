"""Compare market-only and opponent-observability price predictors."""

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

HORIZONS = (12, 24)
PRODUCTS = ("WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON")


def market_feature_names(rows: list[dict[str, Any]]) -> list[str]:
    products = sorted({product for row in rows for product in row["market_prices"]})
    shops = sorted({shop for row in rows for shop in row.get("town_shop_counts", {})})
    return (
        ["day", "hour", "price_trend_12", "price_trend_24"]
        + [f"product_{product}" for product in PRODUCTS]
        + [f"price_{product}" for product in products]
        + [f"inventory_{product}" for product in products]
        + [f"shop_{shop}" for shop in shops]
    )


def opponent_feature_names() -> list[str]:
    names = ["opponent_money", "opponent_hands", "opponent_quadrants",
             "opponent_total_plants", "opponent_mean_age_all"]
    for product in PRODUCTS:
        names.extend((
            f"opponent_count_{product}",
            f"opponent_mean_age_{product}",
            f"opponent_near_mature_{product}",
        ))
    return names


def value(row: dict[str, Any], name: str) -> float:
    if name in row and isinstance(row[name], (int, float)):
        return float(row[name])
    if name.startswith("product_"):
        return float(row["product"] == name.removeprefix("product_"))
    if name.startswith("price_"):
        return float(row["market_prices"].get(name.removeprefix("price_"), 0))
    if name.startswith("inventory_"):
        return float(row["market_inventory"].get(name.removeprefix("inventory_"), 0))
    if name.startswith("shop_"):
        return float(row.get("town_shop_counts", {}).get(name.removeprefix("shop_"), 0))
    return float(row.get(name, 0.0))


def matrix(rows: list[dict[str, Any]], names: list[str]) -> np.ndarray:
    return np.asarray([[value(row, name) for name in names] for row in rows], dtype=float)


def fit_ridge(rows: list[dict[str, Any]], names: list[str], target: str,
              lam: float = 10.0) -> dict[str, np.ndarray]:
    x = matrix(rows, names)
    y = np.asarray([float(row[target]) for row in rows])
    mean = x.mean(axis=0)
    std = x.std(axis=0)
    std[std == 0.0] = 1.0
    xs = (x - mean) / std
    design = np.column_stack((np.ones(len(xs)), xs))
    penalty = np.eye(design.shape[1]) * lam
    penalty[0, 0] = 0.0
    weights = np.linalg.solve(design.T @ design + penalty, design.T @ y)
    return {"mean": mean, "std": std, "weights": weights}


def predict(model: dict[str, np.ndarray], rows: list[dict[str, Any]],
            names: list[str]) -> np.ndarray:
    xs = (matrix(rows, names) - model["mean"]) / model["std"]
    return np.column_stack((np.ones(len(xs)), xs)) @ model["weights"]


def metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    error = predicted - actual
    active = actual != 0.0
    return {
        "rows": int(len(actual)),
        "nonzero_rows": int(np.sum(active)),
        "mae": float(np.mean(np.abs(error))),
        "rmse": float(math.sqrt(np.mean(error ** 2))),
        "direction_accuracy": float(np.mean(np.sign(predicted) == np.sign(actual))),
        "nonzero_mae": (
            float(np.mean(np.abs(error[active]))) if np.any(active) else 0.0
        ),
        "nonzero_direction_accuracy": (
            float(np.mean(np.sign(predicted[active]) == np.sign(actual[active])))
            if np.any(active) else 0.0
        ),
    }


def model_comparison(
    subset: list[dict[str, Any]], *, target: str,
    market_model: dict[str, np.ndarray], enhanced_model: dict[str, np.ndarray],
    market_names: list[str], enhanced_names: list[str],
) -> dict[str, Any]:
    actual = np.asarray([float(row[target]) for row in subset])
    market_pred = predict(market_model, subset, market_names)
    enhanced_pred = predict(enhanced_model, subset, enhanced_names)
    market_metrics = metrics(actual, market_pred)
    enhanced_metrics = metrics(actual, enhanced_pred)
    return {
        "zero_change_baseline": metrics(actual, np.zeros(len(actual))),
        "market_only_ridge": market_metrics,
        "market_plus_opponent_ridge": enhanced_metrics,
        "opponent_feature_mae_improvement": (
            market_metrics["mae"] - enhanced_metrics["mae"]
        ),
        "opponent_feature_relative_mae_improvement": (
            (market_metrics["mae"] - enhanced_metrics["mae"])
            / market_metrics["mae"] if market_metrics["mae"] else 0.0
        ),
    }


def evaluate(rows: list[dict[str, Any]], lam: float) -> dict[str, Any]:
    train = [row for row in rows if row["strict_partition"] == "train"]
    if not train:
        raise ValueError("strict train partition is empty")
    market_names = market_feature_names(rows)
    enhanced_names = market_names + opponent_feature_names()
    report: dict[str, Any] = {
        "rows": len(rows),
        "episode_groups": len({(r["scenario"], r["seed"], r["seat"]) for r in rows}),
        "market_feature_count": len(market_names),
        "enhanced_feature_count": len(enhanced_names),
        "partitions": {},
    }
    for horizon in HORIZONS:
        target = f"price_delta_{horizon}"
        market_model = fit_ridge(train, market_names, target, lam)
        enhanced_model = fit_ridge(train, enhanced_names, target, lam)
        horizon_report = {}
        for partition in ("train", "validation", "test"):
            subset = [row for row in rows if row["strict_partition"] == partition]
            if not subset:
                continue
            overall = model_comparison(
                subset, target=target,
                market_model=market_model, enhanced_model=enhanced_model,
                market_names=market_names, enhanced_names=enhanced_names,
            )
            overall["by_product"] = {
                product: model_comparison(
                    [row for row in subset if row["product"] == product],
                    target=target, market_model=market_model,
                    enhanced_model=enhanced_model,
                    market_names=market_names, enhanced_names=enhanced_names,
                )
                for product in PRODUCTS
                if any(row["product"] == product for row in subset)
            }
            horizon_report[partition] = overall
        report["partitions"][str(horizon)] = horizon_report
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--ridge-lambda", type=float, default=10.0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [
        json.loads(line) for line in args.dataset.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    report = evaluate(rows, args.ridge_lambda)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Report saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
