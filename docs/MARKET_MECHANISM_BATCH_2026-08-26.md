# Market-mechanism batch — 2026-08-26

## Scope

This batch answers four causal questions with matched seeds, both player seats,
and a fixed focal policy (`ECONOMIC_V5`).  Each product-layer result uses three
seeds and both seats (six treatment games and six matched controls).  A
dedicated single-product producer was required for TOMATO/STRAWBERRY: the
ordinary V5 hold policy had zero of both products available to sell at day 18.

The data are local mechanism evidence, **not** a claim about leaderboard
strength.  The frozen opponent and its production mix are deliberately fixed.

## 1. Buy shock and recovery: WHEAT / FERTILIZER

At day 18, a held-policy opponent bought 15 units.

| Product | Actual buy | Price change after 1 h | Price change after 48 h | Inventory change after 1 h | Inventory change after 48 h |
| --- | ---: | ---: | ---: | ---: | ---: |
| WHEAT | 15 | +1 | +2 (mean; individual runs +2 to +3) | -18 to -19 | -41 to -89 |
| FERTILIZER | 15 | +2 | +2 | -11 | -11 |

Result: both buys move the market immediately.  There is no observed return to
the pre-shock price during the next 48 hours in this setting; WHEAT continues
to tighten because normal demand remains active, while FERTILIZER stays at the
post-buy state.

Raw reports:

- `runs/mechanisms/market_lab_buy_wheat_26000_3.json`
- `runs/mechanisms/market_lab_buy_fertilizer_26000_3.json`

## 2. Product-layer supply shocks at day 18

Price and inventory values are changes from immediately before the forced sale.
The `30` cap means an upper bound, not a promise that 30 units exist.

| Product | Nominal cap | Mean actual sale | Price +1 h | Price +4 h | Price +12 h | Price +24 h | Price +48 h | Inventory +1 h |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| TOMATO | 5 | 5 | -0.33 | -0.33 | +0.17 | +0.67 | +1.67 | +2.67 |
| TOMATO | 15 | 15 | -1.67 | -1.67 | -1.33 | -0.83 | +0.50 | +12.67 |
| TOMATO | 30 | 24 | -4.33 | -4.33 | -4.00 | -3.50 | -2.33 | +21.67 |
| STRAWBERRY | 5 | 5 | -0.33 | -0.33 | +1.83 | +4.67 | +11.00 | +1.50 |
| STRAWBERRY | 15 | 15 | -5.00 | -5.00 | -2.83 | +0.67 | +7.17 | +11.50 |
| STRAWBERRY | 30 | 16 | -5.50 | -5.50 | -3.17 | +0.00 | +6.67 | +12.50 |

Findings:

- TOMATO has a clear dose response.  Its 24-unit shock is still depressing
  price after 48 h, so the supply effect is persistent.
- STRAWBERRY has a much sharper response around 15 units; the 30-unit cap only
  had 16 units available and gave little additional immediate price drop.  It
  recovers faster than TOMATO in these runs.
- Therefore the agent should not use one universal "sell immediately" rule.
  It needs product-specific supply-risk thresholds and inventory-aware timing.

The focal final-score deltas are noisy and secondary here: TOMATO caps 5/15/30
gave -93/-303/-270 mean points; STRAWBERRY gave -127/-102/-119.  They should
be re-tested on a modern opponent pool before becoming submission logic.

Raw reports:

- `runs/mechanisms/market_lab_tomato_supplier_cap{5,15,30}_26000_3.json`
- `runs/mechanisms/market_lab_strawberry_supplier_cap{5,15,30}_26000_3.json`
- `reports/market_mechanism_product_layers_26000_3.json`

## 3. Observability test: opponent-field counts

The lab now records public opponent crop counts at the shock time and one day
before it.  This first test is **not identifiable**:

- TOMATO count one day before the shock was always 0.
- STRAWBERRY count one day before the shock was always 4.
- A constant feature has no variance, so its Pearson correlation with a later
  price change is mathematically undefined (`null`), not evidence of zero
  predictive value.

Conclusion: do not add opponent-crop-count logic to the agent yet.  The next
valid experiment must vary public crop stages/plot counts (e.g. early/medium/
late planting policies and several shock days), then evaluate out-of-sample
prediction of a future 12–24 h supply shock.  This is an observability
question, not merely another sale-cap sweep.

## Implementation changes

- `scripts/market_mechanism_lab.py` supports `SELL` and `BUY_PRODUCT`, exact
  recovery windows, actual order capture, and `--producer single_product`.
- `scripts/analyze_market_mechanisms.py` labels source, producer, nominal cap,
  actual quantity, and public crop observations.
- Focused market tests pass (7 tests).  The long OpenSpiel game-list messages
  emitted on import are dependency noise; they are unrelated to the experiment
  outcomes.

## Decision for the competition agent

Do now: retain the data and use it to define candidate sell-threshold features.

Do not do now: hard-code the numerical table into V5, claim a general opponent
model, or train a predictor from this constant-feature data.

Next mechanism gate: build heterogeneous public-production opponents and test
whether observed crop count/stage, market inventory, price trend, and Town
state predict the next 24-hour price movement better than a market-only
baseline.
