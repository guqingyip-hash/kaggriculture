# Heterogeneous-opponent market observability gate — 2026-08-26

## Question

Can public opponent fields improve prediction of market prices 12–24 hours
ahead beyond information already present in market prices, inventory, trends,
time, and Town state?

## Design

- Fixed focal policy: `ECONOMIC_V5`.
- Eight heterogeneous producers: early/mid/late starts, 6/20 target plots,
  TOMATO, STRAWBERRY, and a late mixed producer.
- Two seeds and both seats: 32 full episodes.
- Public observations every six hours.
- Targets: price change after 12 and 24 hours for five crops.
- 18,560 labelled rows, but only 32 episode groups. Rows from one
  scenario/seed/seat never cross the strict train/validation/test boundary.
- Test contains unseen production scenarios (`tomato_early_large` and
  `strawberry_mid_large`), not random neighbouring hours from training games.

Models:

1. zero-change baseline;
2. ridge on market prices, inventories, 12/24-hour trends, time and Town;
3. the same ridge plus public opponent money, hands, quadrants, crop counts,
   mean crop ages and near-mature counts.

## Strict-test result

| Horizon | Market-only MAE | + opponent MAE | MAE change | Market-only active direction | + opponent active direction |
| --- | ---: | ---: | ---: | ---: | ---: |
| 12 h | 1.742 | 2.070 | **18.85% worse** | 59.16% | **63.51%** |
| 24 h | 3.829 | 4.469 | **16.71% worse** | 52.23% | **59.66%** |

Per-product test direction generally improved for WHEAT, TOMATO, STRAWBERRY
and MELON, but magnitude MAE became worse for every product except a small
1.31% MELON improvement at 24 h. CARROT was unstable.

The zero-change baseline has lower aggregate MAE because many six-hour samples
contain no price movement. It has 0% direction accuracy on actual non-zero
events, so aggregate MAE alone is not a useful decision criterion.

## Decision

**Reject integration into the submitted agent.**

Public field state contains a weak directional signal, especially at 24 h,
but the current linear model cannot calibrate magnitude and does not provide a
stable out-of-sample gain. The result supports more research, not a production
feature.

## Next valid experiment

1. Increase to at least 10–20 seed groups and add naturally selling frozen
   opponents beyond synthetic crop schedules.
2. Use a two-stage model: first classify whether/direction a price moves, then
   regress magnitude only for predicted active events.
3. Add time-to-harvest histograms rather than only mean age/near-mature count.
4. Evaluate economic decision value: whether predicted direction improves
   buy/sell timing in matched rollouts, not only statistical MAE.
5. Promote only if the enhanced model improves held-out episode groups and
   final economic return without harming worst-case seeds.

## Artifacts

- Dataset: `runs/datasets/market_observability_26300_2.jsonl`
- Manifest: `runs/datasets/market_observability_26300_2.manifest.json`
- Analysis: `reports/market_observability_26300_2.json`
- Collector: `scripts/collect_market_observability.py`
- Analyzer: `scripts/analyze_market_observability.py`

An analysis bug found during the first pass treated `price_trend_12/24` as
product names because of a prefix collision. The dataset was unaffected; the
analyzer was corrected and re-run before the results above were accepted.
