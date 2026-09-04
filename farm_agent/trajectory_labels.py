"""Leakage-safe labels for long-horizon value learning from daily snapshots.

The collector supplies a chronological sequence of public/own decision-time
snapshots.  This module never invents a missing future day: unavailable
horizons are explicitly masked, so a short episode cannot silently become a
zero-return training target.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


DEFAULT_HORIZONS = (1, 3, 7, 15)


def attach_horizon_labels(
    daily_rows: Iterable[dict[str, Any]],
    *,
    terminal_score: float,
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
) -> list[dict[str, Any]]:
    """Attach cash-return targets from each daily decision state.

    Rows must contain at least ``day`` and ``money``.  A horizon label is
    valid only when the exact target day was observed.  The terminal target is
    always ``terminal_score - current_money`` because it is a post-episode
    learning label, never an agent input.
    """
    if not horizons or any(day <= 0 for day in horizons):
        raise ValueError("horizons must contain positive day offsets")

    ordered = sorted((dict(row) for row in daily_rows), key=lambda row: int(row["day"]))
    days = [int(row["day"]) for row in ordered]
    if len(set(days)) != len(days):
        raise ValueError("daily snapshots must contain at most one row per day")
    by_day = {int(row["day"]): row for row in ordered}

    labelled: list[dict[str, Any]] = []
    for row in ordered:
        current_day = int(row["day"])
        current_money = float(row["money"])
        output = dict(row)
        output["return_terminal"] = float(terminal_score) - current_money
        output["terminal_score"] = float(terminal_score)
        for horizon in horizons:
            future = by_day.get(current_day + horizon)
            prefix = f"t_plus_{horizon}"
            output[f"{prefix}_available"] = future is not None
            output[f"{prefix}_target_day"] = current_day + horizon
            output[f"{prefix}_future_money"] = None if future is None else float(future["money"])
            output[f"return_{prefix}"] = (
                None if future is None else float(future["money"]) - current_money
            )
        labelled.append(output)
    return labelled
