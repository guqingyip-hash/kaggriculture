# Root-cause execution and capital gate — 2026-08-28

## Scope

This gate converts the current diagnosis into reproducible tools without
changing `main.py`.  The purpose is to prevent two common errors:

1. calling every visible-but-unworked tile an executor bug;
2. calling a day-zero cash snapshot a measure of daily worker capacity.

## New evidence interfaces

| Layer | Artifact | What it measures | What it must not claim |
|---|---|---|---|
| Execution | `farm_agent.execution_diagnostics` | PASS cause under the exact selected policy | historical persistent queue assignment from a replay |
| Execution run | `scripts/audit_policy_pass_causes.py` | policy exclusion, resource block, ownership, deadline, allocator-gap counts | every PASS is avoidable |
| Capital | `farm_agent.capital_ledger` | observed start-of-day cash plus intraday peak worker capacity | cash change equals causal profit |
| Capital run | `scripts/audit_capital_flow.py` | daily funding, capacity, stock and land trajectory | a route is good from one seed |
| Macro strategy | `farm_agent.stage_contract` | explicit cash/calendar/land-gated production routes | a static contract is the submitted policy |
| Route test | `scripts/evaluate_stage_routes.py` | matched route comparison | promotion from a smoke test |

## First smoke observations

The policy-aware PASS smoke against `pass`, seed 34200, both seats produced:

| Cause | Count |
|---|---:|
| policy-excluded visible work | 1,044 |
| claimed by another unit | 246 |
| day-end unreachable | 38 |
| reconstructed allocator gap | 13 |
| no policy task | 2 |

This changes the hypothesis materially: the older reachable-PASS detector was
mostly seeing work that the daily portfolio did not recognise, not direct proof
of a matching bug.  This smoke is not a champion-pool result.

The initial capital audit mistakenly sampled only hour zero.  Kaggriculture
hands reset overnight, so this reported zero workers even when the agent had
hired.  The corrected ledger reports both `hands` (start) and `peak_hands`
(intraday).  That correction is guarded by a unit test.

## Explicit macro routes

Two isolated candidates are available:

- `cashflow_crop`: short-cycle bootstrap → first payout → reinvest → gated
  expansion → crop compound → liquidation.
- `global_task_livestock`: same protected opening, then animal compound only
  from day 10, with at least two quadrants and $8,500 cash.

The one-seed `pass` smoke has no competitive meaning, but verifies both routes
complete with zero errors.  The livestock route scored 16,927.5 mean versus
11,808.5 for the crop route.

The first frozen-pool smoke (V16/V17, seed 34310, both seats) rejected both
static contracts: `cashflow_crop` scored 15,382.5 with mean margin -133,011.5;
`global_task_livestock` scored 13,660.5 with mean margin -136,393.5.  Both had
zero errors, but neither is a basis for EA expansion or promotion.  This is a
useful negative result: a safe stage schedule alone does not reproduce the
champion production loop.

## Required run order

```powershell
# 1. Determine whether a poor episode is portfolio coverage, resource flow,
#    ownership, deadline, or a likely allocation gap.
.\.venv\Scripts\python.exe scripts\audit_policy_pass_causes.py `
  --seeds 3 --start-seed 34400 `
  --output reports\policy_pass_causes_34400.json

# 2. Compare capital trajectories on exactly the same opponent/seed manifest.
.\.venv\Scripts\python.exe scripts\audit_capital_flow.py `
  --seeds 3 --start-seed 34400 `
  --output reports\capital_flow_34400.json

# 3. Re-test a revised route only after it changes a named causal mechanism;
#    do not search the rejected static contracts blindly.
.\.venv\Scripts\python.exe scripts\evaluate_stage_routes.py `
  --seeds 3 --start-seed 34500 `
  --output reports\stage_routes_34500.json
```

## EA / ETO connection

Do not use the cheap mechanism score as a final fitness.  The existing
livestock transfer probe is the allowed initialization source:

1. seed candidate populations from `global_task_proven`, plus the diverse
   `crop_capital` and `cashflow_safe` arms;
2. reject genomes that fail the stage cash/land gates before rollout;
3. use a small matched rollout to rank finalists by win rate and lower-tail
   score difference;
4. fit a surrogate only on completed real-environment labels, split by genome;
5. use Town/opponent conditions only to choose among routes that have already
   survived the prior gates.

This keeps ETO as experience reuse and EA as constrained parameter search,
instead of pretending either can repair an unfunded execution chain.

## Targeted coverage candidate

The policy-aware audit suggested a concrete failure hypothesis: daily portfolio
selection can stop generating work for crops planted under a previous plan.
`experiment_agents/execution_existing_crop_coverage.py` tests only that
hypothesis.  It appends maintenance-only crop plans for already planted,
unselected crops; those plans have `last_planting_day=-1`, so it cannot use
the mechanism to buy or plant new unselected crops.

The first V16 smoke at seed 34400, both seats, rejected promotion: the baseline
scored 29,767 / 29,281, while coverage scored 29,169 / 29,281.  There were no
agent errors, but no improvement.  Retain the diagnostic result and do not
include this flag in EA.

The refined audit then showed that nearly all apparent excluded MELON harvests
were actually `deferred_harvest_by_policy`: partial yield is visible before the
policy's planned full-yield harvest day.  A one-day-earlier harvest candidate
was decisively worse on the same V16 seed/seat pair (27,159 / 27,199).  Hence
the waiting rule is not idle execution and must not be optimized as a PASS
reduction target.  This rules out the current local executor/harvest-timing
hypotheses and moves the next gate to the capital/product growth mechanism.

## Trace-derived staged livestock bootstrap

Capital-flow comparison now identifies the first large structural gap.  In a
single-seed descriptive trace, frozen V16 uses nearly all $3,000 on day 0 and
then compounds quickly: it reaches two quadrants by day 8, three by day 12,
and about $100k cash by day 24.  The promoted agent remains at one quadrant
and roughly $1.5k cash through day 12.  This is a profile comparison, not a
matched causal estimate: V16 was observed against a different opponent
configuration, so it must not be used to assign an exact dollar value to a
single V16 action.

The frozen V16 action trace nevertheless supplies a testable opening shape:
start with one COW and one SHEEP, add one COW on days 5--8, sustain feed/care/
fertilizer work, and expand land only after cash permits it.  This was encoded
as the isolated `v16_bootstrap_livestock` experiment, not as a replay or a
default policy.  It uses the ordinary market/task/legality layers and forces
the macro candidate only for A/B evaluation.

Matched results (both seats, zero agent-error turns):

| Frozen opponent | Seeds | Promoted mean own score | Bootstrap mean own score | Promoted mean margin | Bootstrap mean margin | Decision |
|---|---:|---:|---:|---:|---:|---|
| V16 premium market | 34400–34401 | 27,708.0 | 31,114.8 | -139,816.0 | -99,095.8 | promising, not promotable |
| V17 market storage | 34400 | 22,151.0 | 26,047.0 | -139,173.0 | -95,752.5 | same direction, still insufficient |

The bootstrap is still 0 wins in these six games.  The correct conclusion is
therefore narrow: the **class** of early livestock + staged capital deployment
has real transfer signal across two strong opponent families; it is not yet a
competitive policy.  Do not move it into `main.py`, expand it in EA, or claim
that it has reproduced the frozen notebooks.

The next causal ablation is three-way, against matched V16/V17 conditions:

1. preserve the 1C/1S opening but disable day-5--8 cow additions;
2. preserve the staged herd but cap land at one quadrant;
3. preserve the staged herd and land but remove crop diversification.

Only components that improve both lower-tail margin and own score across held
out seeds can enter a constrained EA genome.  This isolates capital-loop
mechanisms before broad parameter search.

### First component smoke (V16, seed 34400, both seats)

| Variant | Mean own score | Mean margin | Interpretation |
|---|---:|---:|---|
| full bootstrap | 25,665.5 | -83,846.5 | reference |
| no cow ramp | 31,884.5 | -124,393.5 | higher self cash, but strongly worse competitive pressure |
| one quadrant | 31,058.0 | -98,634.0 | expansion helps the margin, but less than staged cows |
| wheat only | 35,268.5 | -84,821.0 | best self cash; competitive margin statistically indistinguishable in this tiny smoke |

All eight games completed with zero agent errors.  These are one-seed smoke
results and are not a promotion basis.  Still, the direction is useful: the
objective must remain score difference / lower tail rather than own cash
alone.  The first constructive follow-up is a **staged-COW + expansion +
wheat-led** candidate, compared to the full bootstrap on held-out V16/V17
seeds.  It must beat the full version on both own cash and lower-tail margin,
not merely one of them.

### Held-out finalist check

The wheat-led crossover is not a single winner.  On V16 seed 34401, it had a
much better mean margin (-86,085.0 versus -114,345.0 for full bootstrap), but
its own score fell sharply (19,063.0 versus 36,564.0).  On V17 seed 34401, it
improved mean margin slightly (-84,835.5 versus -90,897.0), while its worst
case was slightly worse (-91,146.0 versus -90,897.0) and its own score also
fell (24,309.5 versus 25,266.0).  Thus it does not clear a robust lower-tail
promotion gate.

Keep `full_bootstrap` and `wheat_led_bootstrap` as two *experimental policy
arms*.  A later context selector may choose between them only after a properly
split dataset demonstrates a reliable relationship between observable market/
opponent features and which arm wins.  Do not encode an unvalidated
hand-written switch or an EA gene for this choice yet.

### Champion-income hypothesis smoke: strawberry x milk

The frozen-champion income trace identified STRAWBERRY and MILK as large
revenue sources.  That is a hypothesis generator, not proof that adding either
component to our current route creates the same loop.  A matched V16 seed
34800, both-seat smoke made this distinction explicit:

| Variant | Mean own score | Mean margin | Result |
|---|---:|---:|---|
| wheat-led baseline | 44,657.5 | -122,189.5 | reference |
| strawberry + staged COW | 31,875.5 | -134,593.0 | rejected |
| strawberry, no COW | 21,972.5 | -134,542.0 | rejected |
| staged COW, no strawberry | 30,528.5 | -102,469.0 | promising only as a margin arm |

All eight games completed with zero agent errors.  The narrow conclusion is
that a static strawberry-led portfolio does **not** reproduce the champion
engine.  The missing mechanism is likely a joint schedule of capital timing,
strawberry maturity, COW placement/care, feed logistics, sales timing, and
Town demand—not a crop flag.  Do not add STRAWBERRY or an 8C/4S target to EA
as an unconditioned gene.  Retain `cow_no_strawberry` only for broader
matched validation, since it improved this smoke's margin despite lower own
cash.

### Selector-data safety repair

`scripts/matched_ablation.py` originally attached terminal Town and own final
board state to its optional feature report.  Those values are outcome leakage
for an opening-arm selector.  The collector now defaults to `feature_step=0`
and logs only the observation at the explicitly requested decision step.  A
nonzero feature step is permissible only if the evaluated policy makes a new
choice there.  Terminal fields are excluded by regression test.  Existing
`v16_bootstrap_features_smoke_34700.json` is display-only and must never be
used as selector training data.

Run the reproducible paired baseline/candidate check with:

```powershell
.\.venv\Scripts\python.exe scripts\run_v16_bootstrap_ablation.py `
  --opponents frozen_notebook_v16_premium_market frozen_notebook_v17_market_storage `
  --seeds 3 --start-seed 34500 `
  --output reports\v16_bootstrap_ablation_34500.json
```

## Promotion gate

No candidate enters `main.py` unless it has all of the following on unseen
seeds against the frozen champion pool:

1. zero agent-error turns;
2. non-inferior win rate;
3. non-inferior P10 and worst-20% score difference;
4. no capital-collapse episode;
5. an explained execution profile, including policy-aware PASS causes.
