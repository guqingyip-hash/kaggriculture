"""Tests for recovery and public-observability analysis."""

import unittest

from scripts.analyze_market_mechanisms import observability_summary, recovery_rows


def snapshot(step, price, inventory, crops=7):
    return {
        "step": step,
        "market_prices": {"MELON": price},
        "market_inventory": {"MELON": inventory},
        "opponent_tile_counts": {"CROP_MELON": crops},
    }


class MarketMechanismAnalysisTests(unittest.TestCase):
    def test_recovery_rows_measure_exact_hour_offsets(self):
        report = {"records": [{
            "regime": "release_day_18", "operation": "SELL", "seed": 1,
            "seat": 0, "release_day": 18, "products": ["MELON"],
            "opponent_day0_actions": [{"day": 18, "action": {"market": [["SELL", "MELON", 5]]}}],
            "event_hours": [
                snapshot(432, 250, 10000), snapshot(433, 247, 10005),
                snapshot(436, 248, 10004), snapshot(444, 249, 10002),
                snapshot(456, 250, 10000), snapshot(480, 250, 10000),
            ],
        }]}
        rows = recovery_rows(report)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["shock_quantity"], 5)
        self.assertEqual(rows[0]["visible_opponent_crop_count"], 7)
        self.assertEqual(rows[0]["price_delta_t1"], -3)
        self.assertEqual(rows[0]["inventory_delta_t48"], 0)

    def test_observability_summary_handles_constant_visible_feature(self):
        summary = observability_summary([
            {"product": "MELON", "shock_quantity": 5, "visible_opponent_crop_count": 7, "price_delta_t1": -3},
            {"product": "MELON", "shock_quantity": 15, "visible_opponent_crop_count": 7, "price_delta_t1": -8},
        ])
        self.assertEqual(summary["MELON"]["correlation_quantity_to_price_delta_t1"], -1.0)
        self.assertIsNone(
            summary["MELON"][
                "correlation_visible_crop_count_day_before_to_price_delta_t1"
            ]
        )
