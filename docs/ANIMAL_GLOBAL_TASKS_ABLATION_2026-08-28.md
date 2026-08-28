# Animal Global Tasks Ablation — 2026-08-28

## Question

Kimi's livestock annuity candidate had a capable market/economy layer, but
animal actions were generated only by per-worker local fallback logic. Does
placing animal service work in the existing persistent global task queue
improve the policy without changing herd composition or market parameters?

## Change

`farm_agent.tasks` now generates animal tasks alongside crop tasks:

- `ANIMAL_HARVEST` for ready animal products;
- `COLLECT_FERTILIZER` when available;
- `CARE` for fed but un-cared animals;
- `FEED`, which has `required_item="WHEAT"`.

The global matcher receives worker inventories and refuses to assign a FEED
task to an empty worker. `experiment_agents/livestock_annuity_global_tasks.py`
is the only candidate that enables these tasks. The promoted entry point
`main.py` remains unchanged.

## Tests

`38` targeted tests passed:

```text
python -m unittest tests.test_animal_global_tasks tests.test_livestock_annuity tests.test_global_tasks
```

They cover task creation, carrier-only FEED assignment, and the existing
multi-species/economics/global-task behaviour.

## Matched champion benchmark

Opponents: `frozen_notebook_public_state` and
`frozen_notebook_shop_guard`; each seed is played from both seats.

| Evaluation | Original Kimi livestock | Global animal tasks | Delta |
|---|---:|---:|---:|
| Seed 32800, 4 games | 9,976.25 mean; 4,695 min | 31,164.75 mean; 23,382 min | +21,188.50 mean |
| Seeds 32801–32802, 8 held-out games | 14,206.75 mean; 2,035 min | 41,085.38 mean; 33,210 min | +26,878.63 mean |

All 12 games of each candidate completed with zero agent-error turns. The
global-task candidate still loses all games to these two champion notebooks;
its held-out mean score difference is `-113,510`. This is evidence that the
execution bottleneck was real, not that the livestock policy is ready for
promotion.

## What is now reusable

1. Kimi's multi-species `AnimalPlan`, feed reserve, Town-conditioned herd, and
   market order budgeting;
2. carrier-constrained global animal service tasks;
3. a direct controlled candidate for future capital/animal experiments.

## Next controlled experiment

Do **not** merge the conservative staged-capital controller into this candidate
yet: its current opening scored only about 14k and would confound a positive
animal-execution result. First measure a small factorial grid around the
validated candidate: animal purchase day, herd size, daily hiring cap, and
land-purchase cash floor. Keep the global task mechanism fixed, use unseen
seeds, and promote only a configuration that improves both mean and lower-tail
score without reducing win rate against the broader frozen pool.
