# Experiment Log

## Record template

| Field | Value |
|---|---|
| Date | |
| Version | |
| Hypothesis | |
| Change | |
| Opponents | |
| Seeds | |
| Seats | |
| Episode budget | |
| Win rate | |
| Coin statistics | |
| Failure cases | |
| Decision | Keep / Reject / Retest |

## 2026-08-22 - Project creation

- Created a separate Kaggriculture project.
- Added a minimal pass-only agent and contract test.
- Added a local runner that will save the first replay.
- No dependency installation, Kaggle login, token handling, or submission was performed.
- Next milestone: run the official environment and inspect the first replay.

## 2026-08-25 - K-002 multi-plot wheat baseline

| Field | Value |
|---|---|
| Date | 2026-08-25 |
| Version | working tree after initial wheat-loop commit |
| Hypothesis | A rule-correct four-plot loop should outperform the single-plot loop and finish reliably |
| Change | Added explicit policy parameters, navigation, four plots, shed return, drop, sale, and multi-run evaluation |
| Opponents | built-in random |
| Seeds | 42, 43, 44, 45, 46 |
| Seats | 0 and 1 |
| Episode budget | 10 games, 720 turns each |
| Completion | 10/10 DONE |
| Mean final coins | 6020.9 |
| Median final coins | 6002.0 |
| Range | 5798.0 to 6288.0 |
| Unit tests | 9/9 passed |
| Failure fixed | Repeated illegal `DROP` away from the shed |
| Decision | Keep as K-002 baseline; do not treat random-opponent score as leaderboard evidence |

## 2026-08-25 - K-003 official opponent-pool baseline

| Field | Value |
|---|---|
| Version | K-002 baseline evaluated by the new K-003 harness |
| Opponents | official `pass`, `random`, and `starter` |
| Seeds | 42, 43, 44 |
| Seats | 0 and 1 |
| Episode budget | 18 games, 720 turns each |
| Completion | 18/18 DONE |
| Win/loss/tie | 18/0/0 |
| Mean final coins | 5947.44 |
| Median final coins | 5952.0 |
| Range | 5805.0 to 6091.0 |
| Mean score difference | +3766.0 |
| Mean simulation time | 0.936 seconds per game |
| Decision | Keep as a smoke-test pool; add stronger frozen and custom opponents before judging strategy quality |

Per-opponent mean scores were 5895.0 against `pass`, 5909.67 against
`random`, and 6037.67 against `starter`. The shared dynamic market means an
opponent can affect our revenue even though farms themselves are separate.

## 2026-08-25 - Frozen champion fairness check

| Field | Value |
|---|---|
| Challenger | current `main.py`, unchanged from K-002 |
| Champion | `main.py` extracted from Git revision `2bce896` |
| Seeds | 42, 43, 44 |
| Seats | 0 and 1 |
| Games | 6 |
| Completion | 6/6 DONE |
| Win/loss/tie | 0/0/6 |
| Mean score difference | 0.0 |
| Decision | Paired evaluation is symmetric and ready for genuine challengers |

Scores varied across seeds, but both identical policies received exactly the
same score within every paired game. This is the expected fairness result.

## 2026-08-25 - Controlled crop-policy comparison

The farming engine was generalized from wheat-specific functions to a shared
`FarmPolicy` and `CropPlan` implementation. Navigation and task priorities were
held constant so crop allocation was the main changed variable.

| Challenger | Games | W/L/T | Mean score | Mean difference | Decision |
|---|---:|---:|---:|---:|---|
| `wheat4` | 10 | 0/0/10 | 5779.0 | 0.0 | Refactor control passed |
| `carrot4` | 10 | 2/8/0 | 5527.8 | -434.4 | Reject as replacement |
| `mixed2x2` initial | 10 | 7/3/0 | 5834.7 | +23.3 | Expand sample |
| `mixed2x2` expanded | 40 | 27/13/0 | 6051.77 | +159.82 | Keep as promising challenger |

The expanded mixed-policy experiment used seeds 42 through 61 and both seats.
All 40 games completed with zero agent-error turns. The main submission policy
remains `wheat4` until the mixed strategy is tested against a broader custom
opponent pool.

An initial wrapper experiment produced a false score of exactly 3000 because
`scripts/evaluate.py` did not put the project root on Python's module path.
Those runs were invalidated. The evaluator now fails immediately on captured
agent stderr instead of silently including broken games in statistics.
