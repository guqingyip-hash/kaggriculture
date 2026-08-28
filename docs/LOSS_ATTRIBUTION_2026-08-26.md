# Loss attribution — E2 terminal audit + E3 action-value trace

Date: 2026-08-26
Author: Kimi
Hypotheses: `docs/EXPERIMENT_LOG.md` (E2/E3 section, registered before the run)
Reports: `reports/e2_terminal_loss_27000.json`, `reports/e3_action_value_27000.json`
Sample: promoted `K009_OPTIMIZATION_V5`, 2 seeds (27000-27001) × both seats ×
2 modern opponents (modern_town_demand, modern_global_v5) = 8 full episodes.
Analysis-only; no policy code changed.

## E2 — where the terminal score leaks

Aggregate means per episode (final score mean 32,390):

| Leak | Mean value | Share of final |
|---|---:|---:|
| Unharvested ready crops (yield in field at season end) | 4,335 | 13.4% |
| Day-end overflow (hand inventories rejected by full shed) | ~1,223 (estimate) | ~3.8% |
| Growing-but-immature sunk seed cost | 413 | 1.3% |
| Unsold shed inventory | 0 | 0% |
| Unsold unit inventories | 0 | 0% |
| Never-planted unlocked tiles | 239.75 tile-days | capacity waste |

Findings:

1. Endgame liquidation of inventory already works (zero terminal stock). The
   leak is **harvest completion**: crops reach yield but are never collected
   before the season ends. Roughly 13% of the final score rots in the field.
2. Shed overflow is small but real, concentrated in automatic day-end hand
   deposits, not manual DROP (zero manual-drop overflow observed).
3. About 240 unlocked tile-days sit empty per episode — capacity that was
   paid for (land) but never planted.

## E3 — where unit-hours go

Aggregate over 8 episodes (all unit actions, both farmer and hands):

| Category | Count | Note |
|---|---:|---|
| move_confirmed | 14,987 | 62% of moves actually move |
| move_no_effect | 9,078 | 38% blocked / day-boundary resets |
| water_no_effect | 5,977 | **86% of WATER requests hit already-watered tiles** |
| water_confirmed | 932 | |
| pass_avoidable | 5,978 | work visibly available, unit idle |
| pass_unavoidable | 12 | |
| harvest_no_effect | 781 | 80% of HARVEST requests find nothing |
| harvest_confirmed | 192 | |
| plant_no_effect | 424 | 41% of PLANT requests fail |
| plant_confirmed | 598 | |
| market batches with no state change | 296 / 587 | half of all market turns |

Findings:

1. The dominant defect is **redundant task claiming**: many units receive the
   same watering/harvesting target, so the first succeeds and the rest burn
   hours. This is a task-allocation layer problem, not a plan-choice problem.
2. Movement waste is structural: day-boundary respawns at the shed make
   late-hour positioning pointless, and blocked moves burn 38% of travel.
3. PASS-idle units coexist with redundant watering — assignment is both
   over- and under-subscribed at once.

## Joint conclusion

The promoted agent's ceiling is currently set by execution efficiency
(redundant targets, wasted moves, unfinished harvest) and capacity usage
(idle tiles), not by daily plan choice. This is consistent with Gate 3's
counterfactual finding that `constant_baseline_v5` beats daily switching:
plan selection matters less than execution quality at the current margin.

Priority order implied by measurement:

1. Fix task claiming (one unit per target, reservation ledger enforced).
2. Fix endgame harvest completion (harvest-by-deadline scheduling).
3. Fill idle unlocked tiles before buying more land.
4. Then return to plan selection / learned ranking.
