# Constrained EA and surrogate policy search

Status: offline research tooling only.  Nothing here changes `main.py` or
promotes a submission.

## Decision layers

| Layer | Genome controls | Existing enforcement |
| --- | --- | --- |
| Execution | `transport_priority_from_day`, `max_hands` | one action/unit/turn; validator; task reservations |
| Recovery/logistics | `liquidate_day`, `shed_pressure_limit` | shed capacity 100; end-of-season deadline |
| Market | `minimum_price_ratio` | product inventory and 10-order limit |
| Investment | `target_quadrants`, `operating_cash_reserve` | land cost/order; shared cash budget |
| Portfolio | premium crop target plots | board capacity and crop harvest cutoff |

Parameters are included only if `to_policy()` maps them to a real existing
`FarmPolicy` field.  Planned but unimplemented controls, such as a separate
sell-urgency coefficient or a land-return threshold, are intentionally absent:
an EA must not optimize dead genes.

## Hard constraints enforced by `repair()`

```text
1 <= target_quadrants <= 4
0 <= total target plots <= 25 * target_quadrants
0 <= max_hands <= 10
0 <= operating_cash_reserve <= 5000
20 <= liquidate_day <= 29
20 <= shed_pressure_limit <= 100
0.0 <= minimum_price_ratio <= 1.5
20 <= transport_priority_from_day <= 30
crop last planting day = 29 - crop max-yield age
```

The EA therefore searches policy configurations, not invalid market actions,
raw Python source, or neural-network weights.

## Fitness stages

```text
400 legal genomes
  -> mechanistic proxy prescreen
  -> Top-K real environment rollouts
  -> fitted ridge surrogate trained on real rollout fitness only
  -> surrogate ranking / EA variation
  -> real validation and untouched test
```

`mechanistic_proxy_fitness` includes projected crop margin, public market
inventory/visible opponent supply, labour capacity, seed/hire/land costs,
cash shortfall, and terminal infeasibility penalties.  It is explicitly *not*
a learned surrogate and cannot authorize a policy change.

Real labels use:

```text
realized_fitness = mean score difference
                 + 0.5 * P10 score difference
                 + 0.5 * worst-20% mean score difference
```

Invalid turns or exceptions reject a genome.  Final promotion still needs a
separate opponent/seed/seat test manifest, positive mean and downside gains,
and zero errors.

## Commands

```powershell
# 1. Generate a reproducible 400-genome proxy-ranked population.
.\.venv\Scripts\python.exe scripts\generate_policy_population.py --population 400 --ea-seed 20260827

# 2. Label a small Top-K with expensive real games (run locally; it is slow).
.\.venv\Scripts\python.exe scripts\evaluate_policy_population.py runs\populations\mechanistic_population_20260827_400.json --top-k 20 --seeds 2 --output runs\labels\policy_rollouts.jsonl

# 3. Fit the transparent surrogate only on those real labels.
.\.venv\Scripts\python.exe scripts\fit_policy_surrogate.py runs\labels\policy_rollouts.jsonl --output runs\models\policy_ridge.json
```

E4 self-sale counterfactual data complements these labels by estimating local
sell/hold causal effects.  It must not be conflated with full-policy terminal
fitness.
