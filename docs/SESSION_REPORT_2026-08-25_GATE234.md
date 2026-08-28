# Session Report — 2026-08-25 — Gate 2 collector, Gate 3 baselines, Gate 4 first neural ranker

Author: Kimi
Baseline: `d42c9a4` (Gate 0), Gate 1 artifacts in `0a4c67e`
Environment: `kaggle-environments==1.32.7`; training env `kaggriculture-ml`
(Conda, Python 3.12.13, torch 2.13.0+cpu, numpy 2.5.2)

## 1. What changed since the last report

- `farm_agent/counterfactual.py`: environment restore, `EpisodeMemory`
  snapshot/restore, forced-plan execution agent, per-candidate rollout.
- `scripts/generate_counterfactual_dataset.py`: counterfactual label
  collector (commit semantics).
- `tests/test_counterfactual.py`: 4 tests (label completeness, determinism
  under matched seed, return identity, selection flags). Full suite: 122/122.
- `scripts/analyze_selector_baselines.py`: Gate 3 selector comparison
  harness (oracle, current total-score, analytic-only, rollout-only,
  constant `baseline_v5`, uniform-random expectation, pure-numpy ridge).
- `scripts/train_plan_ranker.py`: Gate 4 residual MLP trainer (runs only in
  the Conda env; reads environment version from the dataset, not the training
  env; standardized target after the first run exposed a scale bug).

## 2. Data produced

- `runs/datasets/counterfactual_25000_1.jsonl`: 84 rows, correctness batch
  (1 opponent × 1 seed × 2 seats × 6 decision days).
- `runs/datasets/counterfactual_gate3_25100.jsonl`: 504 rows = 3 opponents
  (modern_town_demand, modern_market_scarcity, modern_global_v5) × 2 seeds
  (25100, 25101) × 2 seats × 6 decision days × 7 candidates, zero errors.

Label semantics: commit — each candidate plan is executed with the production
execution overrides from the decision point to episode end under the matched
seed. This measures plan-choice quality, not the realized agent (which
re-selects daily).

## 3. Gate 3 results (504 rows, 72 decision points)

Report: `reports/gate3_selector_baselines_25100.json`.

Mean counterfactual return from the decision point:

| Selector | train (6 pts) | validation (54 pts) | test (12 pts) |
|---|---:|---:|---:|
| oracle (upper bound) | 33998.8 | 26574.6 | 38198.2 |
| current total_score | 27906.2 | 20670.2 | 30489.4 |
| constant baseline_v5 | **31829.0** | **21458.6** | **32614.6** |
| rollout_only | 25854.2 | 20242.2 | 24607.4 |
| uniform-random expectation | 29151.8 | 21125.8 | 30177.6 |

Findings:

1. **The strongest named non-neural baseline is `constant_baseline_v5`.** It
   beats the current analytical selector on all three partitions (mean and
   regret). Under commit semantics, the selector's daily plan choice destroys
   value relative to always executing baseline_v5.
2. The ridge ranker's argmax coincides with total_score on all 72 decision
   points. Root cause: within one decision point all state features are
   identical across candidates, so a linear model can only re-weight the
   three heuristic scores — it cannot beat the existing blend. Any learned
   improvement must come from state × score interactions (nonlinear models).
3. The oracle gap is large (roughly 5-8k coins per decision point), so
   better selection has real headroom.
4. `rollout_score` alone is actively harmful (worst selector everywhere).

## 4. Gate 4 results (residual MLP, 35→64→32→1)

Artifacts: `runs/models/gate4_norm/` (manifest with feature schema,
normalization, seed, dataset SHA256, weights SHA256).

First attempt (unstandardized target) failed as a modeling baseline: train
MSE 6.97e8, predictions never changed any argmax. After standardizing the
residual target (train MSE 0.059 in standardized units):

| Metric | train | validation | test |
|---|---:|---:|---:|
| MLP blend regret | 161.7 | 4614.9 | 9971.5 |
| current selector regret | 6092.7 | 5904.5 | 7708.8 |
| constant baseline_v5 regret | 2169.8 | 5116.0 | 5583.7 |

- Pairwise ranking accuracy: MLP 0.5532 vs current 0.5570 (no improvement).
- CPU inference: 0.085 ms/row — 585× under the 50 ms budget.
- Train regret 161.7 vs test 9971.5: textbook overfitting on 6 training
  decision points (42 rows).

**Decision: rejected at the current data scale.** The model beats the current
selector on validation but loses to it on test, loses to constant
`baseline_v5` on test, and does not improve pairwise ranking accuracy. Per
the Gate 4 task contract, no Gate 5 integration is proposed. The blocker is
data volume (42 train rows, 6 decision-point groups), not the architecture;
the training/inference/manifest pipeline itself works end to end.

## 5. What this means for Gate 2's corpus target

- The counterfactual collector is proven; the 10000-row target now needs
  compute, not design. Rough throughput measured: one full episode plus 42
  counterfactual rollouts takes about 5-7 minutes per
  (opponent, seed, seat) triple; parallelize by opponent/seed for the next
  batch.
- More decision-point diversity matters more than more days per episode:
  train partitions need many independent (seed, opponent, Town) groups.
- Keep commit semantics; record the semantics string in every metadata file
  (already implemented).

## 6. Reproduction commands

```powershell
# counterfactual collection (project venv)
.\.venv\Scripts\python.exe scripts\generate_counterfactual_dataset.py --opponents modern_town_demand modern_market_scarcity modern_global_v5 --seeds 2 --start-seed 25100 --decision-days 0,5,10,15,20,25 --output runs\datasets\counterfactual_gate3_25100.jsonl

# Gate 3 baselines (project venv)
.\.venv\Scripts\python.exe scripts\analyze_selector_baselines.py runs\datasets\counterfactual_gate3_25100.jsonl --output reports\gate3_selector_baselines_25100.json

# Gate 4 training (Conda env, CPU)
C:\Users\spsye\anaconda3\envs\kaggriculture-ml\python.exe scripts\train_plan_ranker.py runs\datasets\counterfactual_gate3_25100.jsonl --output-dir runs\models\gate4_norm
```

## 7. Open items

- Gate 2 full corpus (10000 rows, ≥20 seed groups) — parallelized collection.
- Gate 4 retry after the corpus exists; keep the rejected run as the
  small-sample control.
- Notebook-derived expert registration (I0/I1) remains pending.
- Git: Gate 2/3/4 artifacts are uncommitted per the Gate 4 task contract
  (no auto-commit); commit only on explicit user approval.
