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
