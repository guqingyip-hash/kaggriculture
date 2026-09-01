# Shadow Context Research Protocol

## Boundary

This track may collect, analyse and predict Town, market and opponent context,
but it must not change the live Base Economy policy before the Base Economy
Gate is passed.

```text
observation -> prediction -> saved for factual comparison
```

It must not yet use predictions to alter a Base Economy action.

## Existing evidence

`runs/datasets/market_observability_26300_5.jsonl` contains 46,400 public
state rows across five products and 80 scenario/seed/seat episode groups. Rows
contain prices, inventory, Town shops, public opponent crop-age features and
12/24-hour price-change labels.

The ridge baseline report is stored at:

`reports/shadow_context/market_observability_ridge_baseline.json`

Its generalisation is mixed: opponent features help in some validation regimes
and products, but do not consistently improve held-out test MAE. This is
evidence against immediately putting a neural price predictor in the action
path.

## Parallel work while Base Economy runs

1. Audit state-level datasets and preserve splits by seed, opponent and Town
   signature.
2. Run a frozen-opponent league using both seats and matched seeds.
3. Define a stable context vector: own assets, public opponent features,
   market prices/inventory, Town signature and time.
4. Train shadow baselines: zero-change, ridge, tree/ensemble, then a small MLP
   only if it wins on held-out groups.
5. Store factual prediction errors without changing the live policy.

## Neural-network admission gate

A small PyTorch MLP is useful only after it beats simple baselines on group-held
out data. Before it may affect a selector, it must satisfy all conditions:

- train/validation/test are separated by seed and opponent/Town groups;
- rows have fixed-horizon future labels;
- it improves RMSE or nonzero-change MAE over ridge on held-out groups;
- calibration and failure cases are reported;
- its output remains shadow-only until a later matched selection test.

## Frozen opponent league

`scripts/run_frozen_opponent_league.py` builds a resumable seat-balanced
round-robin. Its default eight-agent pool has:

```text
C(8, 2) pairs x 2 seeds x 2 seats = 112 games
```

It writes an immutable manifest, resumable game labels, pairwise mean deltas
and an aggregate ranking. The league is run separately from the live Base
Economy loop so it does not contend for its eight rollout workers.
