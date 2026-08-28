# ETO Livestock Transfer Probe 33102: Final Decision

## Design

Five source arms each contributed 25 repaired livestock genomes.  Every
genome was evaluated on two seeds, two frozen opponents, and both seats:
`25 × 2 × 2 × 2 = 200` episodes per arm, 1,000 episodes total.  The matched
target-domain control was `target_only`.

All 1,000 episodes completed with zero agent-error turns.  The detailed,
machine-readable report is `reports/eto_transfer_probe_33102_final.json`.

## Results

| Source arm | Mean final score | Mean score difference | Gain vs target-only (score) | Gain vs target-only (difference) | 95% bootstrap difference-gain interval |
| --- | ---: | ---: | ---: | ---: | --- |
| target_only | 20,258.72 | -51,356.21 | — | — | — |
| kimi_herd | 25,760.71 | -45,966.09 | +5,501.99 | +5,390.12 | [-2,717.79, +13,975.06] |
| cashflow_safe | 28,476.28 | -38,470.40 | +8,217.56 | +12,885.81 | [+3,392.64, +22,077.82] |
| crop_capital | 30,255.17 | -41,356.78 | +9,996.45 | +9,999.43 | [+1,541.64, +18,517.67] |
| global_task_proven | 35,305.01 | -34,195.00 | +15,046.29 | +17,161.21 | [+8,846.71, +24,909.98] |

## Decision

1. **Adopt `global_task_proven` as the primary ETO initialization prior.** It
   is the largest and most stable gain across all matched conditions.
2. **Retain `crop_capital` and `cashflow_safe` as secondary diverse priors.**
   They show positive difference-gain intervals and prevent the EA from
   collapsing onto only one herd family.
3. **Do not promote `kimi_herd` into initialization.** Its difference-gain
   interval crosses zero.  Keep it as an exploration arm and a frozen-source
   comparison, not evidence of reliable transfer.
4. **Do not call this a winning policy.** Even the best arm still has a mean
   negative score difference against the two strong frozen opponents.  The
   evidence supports better initialization, not leaderboard readiness.

## Next Gate

Before using the accepted priors in EA, compare the current daily policy
selector with `COMMITTED_OPTIMIZER_3D` under matched seeds, seats and strong
frozen opponents.  If commitment improves score difference without reducing
robustness, use the same plan-contract layer for the subsequent EA policies.
