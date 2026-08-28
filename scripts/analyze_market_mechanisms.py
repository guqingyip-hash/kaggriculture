"""Analyze recovery and observability from market-mechanism-lab reports."""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


RECOVERY_OFFSETS = (1, 4, 12, 24, 48)


def snapshot_at(record: dict[str, Any], step: int) -> dict[str, Any] | None:
    return next(
        (snapshot for snapshot in record.get("event_hours", [])
         if int(snapshot.get("step", -1)) == step),
        None,
    )


def daily_snapshot_at(record: dict[str, Any], day: int) -> dict[str, Any] | None:
    """Return the hour-zero public observation for a prior day."""
    return next(
        (snapshot for snapshot in record.get("daily", [])
         if int(snapshot.get("day", -1)) == day),
        None,
    )


def shock_quantity(record: dict[str, Any], product: str) -> int:
    day = record.get("release_day")
    if day is None:
        return 0
    for entry in record.get("opponent_day0_actions", []):
        if int(entry.get("day", -1)) != int(day):
            continue
        return sum(
            int(order[2]) for order in entry.get("action", {}).get("market", [])
            if len(order) >= 3 and order[1] == product
        )
    return 0


def recovery_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for record in report.get("records", []):
        shock_day = record.get("release_day")
        if shock_day is None:
            continue
        shock_step = int(shock_day) * 24
        before = snapshot_at(record, shock_step)
        if before is None:
            continue
        lead = daily_snapshot_at(record, int(shock_day) - 1)
        for product in record.get("products", []):
            row: dict[str, Any] = {
                "source": str(report.get("_source", "unknown")),
                "regime": record["regime"],
                "operation": record.get("operation"),
                "producer": report.get("metadata", {}).get("producer", "hold"),
                "seed": record["seed"],
                "seat": record["seat"],
                "shock_day": shock_day,
                "product": product,
                "shock_quantity": shock_quantity(record, product),
                "max_units_per_product": record.get("max_units_per_product"),
                "visible_opponent_crop_count": int(
                    before.get("opponent_tile_counts", {}).get(
                        f"CROP_{product}", 0
                    )
                ),
                "visible_opponent_crop_count_day_before": (
                    int(lead.get("opponent_tile_counts", {}).get(
                        f"CROP_{product}", 0
                    )) if lead is not None else None
                ),
                "pre_price": int(before["market_prices"][product]),
                "pre_inventory": int(before["market_inventory"][product]),
            }
            for offset in RECOVERY_OFFSETS:
                after = snapshot_at(record, shock_step + offset)
                if after is None:
                    row[f"price_delta_t{offset}"] = None
                    row[f"inventory_delta_t{offset}"] = None
                else:
                    row[f"price_delta_t{offset}"] = (
                        int(after["market_prices"][product]) - row["pre_price"]
                    )
                    row[f"inventory_delta_t{offset}"] = (
                        int(after["market_inventory"][product]) - row["pre_inventory"]
                    )
            rows.append(row)
    return rows


def pearson(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 2:
        return None
    xs, ys = zip(*pairs)
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in pairs)
    denominator = math.sqrt(
        sum((x - mean_x) ** 2 for x in xs)
        * sum((y - mean_y) ** 2 for y in ys)
    )
    return None if denominator == 0 else round(numerator / denominator, 6)


def observability_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["product"]].append(row)
    summary = {}
    for product, product_rows in grouped.items():
        valid = [row for row in product_rows if row.get("price_delta_t1") is not None]
        quantity_pairs = [
            (float(row["shock_quantity"]), float(row["price_delta_t1"]))
            for row in valid
        ]
        visible_pairs = [
            (float(row["visible_opponent_crop_count_day_before"]),
             float(row["price_delta_t1"]))
            for row in valid
            if row.get("visible_opponent_crop_count_day_before") is not None
        ]
        summary[product] = {
            "rows": len(product_rows),
            "valid_one_hour_rows": len(valid),
            "mean_price_delta_t1": round(
                sum(row["price_delta_t1"] for row in valid) / len(valid), 4
            ) if valid else None,
            "correlation_quantity_to_price_delta_t1": pearson(quantity_pairs),
            "correlation_visible_crop_count_day_before_to_price_delta_t1": pearson(visible_pairs),
        }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    sources = []
    for path in args.inputs:
        report = json.loads(path.read_text(encoding="utf-8"))
        report["_source"] = str(path)
        rows.extend(recovery_rows(report))
        sources.append(str(path))
    output = {
        "sources": sources,
        "recovery_offsets_hours": list(RECOVERY_OFFSETS),
        "rows": rows,
        "observability_summary": observability_summary(rows),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output["observability_summary"], indent=2))
    print(f"Analysis saved to: {args.output}")


if __name__ == "__main__":
    main()
