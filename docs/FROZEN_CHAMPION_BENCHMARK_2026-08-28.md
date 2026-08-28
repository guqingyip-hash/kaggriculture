# Frozen champion benchmark

Date: 2026-08-28

## Purpose

The two notebook-derived agents are long-term champion targets, not expected
first-iteration wins. Progress is measured by shrinking score difference,
then producing isolated wins, and finally improving cross-seed win rate.

## Unseen-seed evaluation

- Seeds: 32300 through 32309.
- Both seats for every seed.
- 20 games per opponent, 40 games per focal agent.
- No agent-error turns.

| Focal | Wins | Losses | Mean score | Mean difference |
|---|---:|---:|---:|---:|
| Legacy | 0 | 40 | 24,148.40 | -124,440.73 |
| Execution V2.1 | 0 | 40 | 23,972.60 | -122,853.80 |

V2.1 improved the public-state mean gap by 3,807.95, but worsened the
shop-guard gap by 634.10. The order of magnitude is unchanged, so execution
V2.1 is not the principal bottleneck against these opponents.

## One-seed action-value comparison

Seed 32400 was traced in both seats. Values below are representative per
episode; the transition classifier is diagnostic rather than a perfect reward
decomposition.

| Metric | Current optimizer | Public-state champion | Shop-guard champion |
|---|---:|---:|---:|
| Final score | 23,779-26,521 | 179,353 | 150,482-150,486 |
| Units observed | 9 | 13 | 13 |
| Unit-hours | 5,250-5,641 | 6,906 | 6,504 |
| Confirmed productive share | 3.5%-4.0% | 12.6% | 20.4% |
| Avoidable-PASS share | 18.2%-25.5% | 8.0% | 4.4% |

The public-state agent contains multiple embedded routes, a 720-step expert
action tape, Town and opponent-state route gates, and targeted market
interventions. The shop-guard agent contains five 719-step route tapes keyed
by shop regimes (`default`, three YARN variants, and `bakery_capital`). Its
route data includes repeated hiring, two land purchases, mixed animal care,
feed, fertilizer collection, harvesting, and selling.

## Scale-only falsification

`execution_v21_scale_crop.py` increased the crop target to 60 plots, daily
hire limit to 12, and land target to three quadrants. Across eight champion
games it scored exactly 500 in every game.

Trace evidence on seed 32500:

- about 1,018 unit-hours instead of 6,500+;
- only 13 confirmed productive actions per episode;
- nine confirmed plants and four confirmed waters per episode;
- no meaningful harvest-and-sale loop.

The fixed policy committed capital to seeds and expansion, reached its $500
reserve, and then could not sustain daily labour before first revenue. Simple
parameter scaling is rejected.

## Required next architecture

The next high-level controller must model a staged capital loop:

1. bootstrap a low-latency source of cash;
2. reserve enough money for repeated daily hiring until first payout;
3. condition land and inventory expansion on realized cash flow;
4. explicitly schedule production, transport, and sale as one chain;
5. select a route from Town shops and observable opponent state;
6. evaluate by win rate and lower-tail score difference against both frozen
   champions.

Milestones should be progressive: first exceed 40k reliably, then 70k, then
100k, then seek isolated wins. A candidate that increases nominal capacity
without a funded production loop must be rejected before large evaluation.
