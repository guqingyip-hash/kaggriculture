# Staged Capital Controller V1 — 2026-08-28

## Purpose

`experiment_agents/staged_capital_candidate.py` is an isolated candidate for
the seven-phase economic plan. It does **not** replace `main.py` and must not
be submitted until it beats the existing baseline under a matched evaluation.

The immediate problem it addresses is cash-flow collapse: a policy that buys
large seed, land, animal, and feed commitments before it can repeatedly hire
workers turns into an under-executed 500-point farm.

## Implemented gates

| Phase | Trigger | Current behaviour |
|---|---|---|
| 1 Bootstrap | Day 0–2 | 6 WHEAT + 4 CARROT; 4 hires/day; 450 cash floor; no land/animals. |
| 2 First payout | Day <=5 and cash remains below 3600 | Short-cycle WHEAT/CARROT only; 5 hires/day; no land/animals. |
| 3 Reinvest | Default middle state | Gradually add TOMATO; 6 hires/day; 1000 cash floor. |
| 4 Expand | Day >=9, one quadrant, cash >=6000 | Allow one land purchase while retaining 1800 cash plus a 500 seed budget. |
| 5 Compound | >=2 quadrants, day >=14, cash >=10000 | Larger crop portfolio; animal purchase intentionally blocked pending verified animal task scheduling. |
| 6 Adapt | >=3 quadrants and day >=18 | Dynamic crop ranking interface is enabled; Town/opponent route selection remains a subsequent experiment. |
| 7 Liquidate | Day >=27 | Stop hiring and land purchase; sell inventory. |

`observed_daily_cash_delta` is recorded from actual previous-day cash in
episode memory. It is deliberately diagnostic only in V1: cash, day, and land
are the hard gates because a one-day cash delta also contains seed and hire
spending, so it is not pure profit.

## Evidence so far

Unit and execution regression: `22` tests passed (`test_capital_controller`,
`test_execution_v2`, `test_global_tasks`).

Matched four-game smoke evaluation against the two frozen notebook champions,
seed 32700, both seats:

| Candidate | Score range | Mean score | Errors | Result |
|---|---:|---:|---:|---|
| staged capital V1 | 14,166–14,655 | 14,359.75 | 0 | Not promotable |

The candidate avoids the 500-point collapse but underperforms the previous
roughly 24k baseline. A one-seed trace against `frozen_notebook_public_state`
shows productive action share 6.2–6.3%, but also 1,788 no-effect moves and
1,184 no-effect waters. The next gate is therefore not more capital tuning:
the task executor must make its current labour produce useful field work.

## Promotion rule

Do not promote this candidate to `main.py` until it passes both:

1. no agent errors and no cash-collapse episodes on an unseen 20+ game pool;
2. at least baseline mean score **and** non-inferior win rate against the
   selected frozen pool.
