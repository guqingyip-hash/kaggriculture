# Execution V2.1 component ablation

Date: 2026-08-28

## Objective

The primary objective is competitive outcome, ordered as:

1. win rate;
2. lower-tail score difference;
3. mean score difference;
4. absolute score as a safety diagnostic.

The production `main.py` was not changed.

## Matched evaluation design

- Environment: Kaggriculture, 720 steps.
- Seeds: 32200 through 32204.
- Seats: both seats for every seed.
- Hard opponent for ablation: `modern_optimization`.
- Full pool: five opponents, five seeds, both seats (50 games).

## Component ablation against modern_optimization

| Candidate | Wins | Losses | Mean difference | Worst difference |
|---|---:|---:|---:|---:|
| Deadline feasibility only | 8 | 2 | 567.4 | -894 |
| Global target reservation only | 6 | 4 | 219.8 | -802 |
| Forced transport priority only | 8 | 2 | 465.5 | -12,028 |
| Deadline + reservation | 9 | 1 | 1,064.1 | -22 |

Forced all-day transport priority caused a severe lower-tail failure. It is
therefore excluded from V2.1. This does not prove that transport scheduling is
useless; it proves that the unconditional rule is unsafe. A later version may
reintroduce transport using value, distance, capacity, and deadline thresholds.

## Full-pool comparison

| Version | Wins | Losses | Ties | Win rate | P10 difference | Worst-20% mean difference |
|---|---:|---:|---:|---:|---:|---:|
| Legacy | 41 | 1 | 8 | 82% | 0.0 | 0.0 |
| Execution V2 | 48 | 2 | 0 | 96% | 2,390.4 | -459.8 |
| Execution V2.1 | 49 | 1 | 0 | 98% | 1,113.2 | 1,064.1 |

Execution V2.1 won every game against four opponents. Against
`modern_optimization`, it scored 9 wins and 1 loss; the only loss was by 22
points. There were no agent-error turns in the 50-game run.

## Decision

Execution V2.1 advances as the current experimental challenger. Its entrypoint
is `experiment_agents/execution_v21_candidate.py`.

Do not promote it to `main.py` yet. The next gate is a larger, more diverse
opponent pool with unseen seeds, followed by replay-level execution auditing.
