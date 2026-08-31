# V5 Macro Hypotheses from Public Benchmark Trajectories

## Evidence boundary

This document uses public day-level observations from one seed, two seats, and
two frozen benchmark opponents. It is an asset-gap measurement, **not** a
policy copy, causal proof, or an imitation label. V5 hypotheses must be tested
by strategies generated from our own genome and evaluated with new seeds.

Trace source: `reports/v4_1148_competitive_public_trace_48000.json`.
Candidate: V4 genome 1148, the robust V4 crossover route.

## Observed public asset gap

| Day | V4 own plants | V16 plants | V17 plants | V4 cows | V16 cows | V17 cows | V4 cash | V16 cash | V17 cash |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 | 11 | 10 | 19 | 0 | 1 | 2 | ~2.06k | ~0.01k | ~0.06k |
| 7 | 11 | 20 | 21 | 2 | 3 | 4 | ~1.01k | ~0.18k | ~1.02k |
| 10 | 11 | 38 | 36 | 2 | 8 | 8 | ~1.02k | ~2.37k | ~2.65k |
| 14 | 10 | 61 | 59 | 7 | 8 | 10 | ~11.65k | ~12.95k | ~17.15k |
| 20 | 8 | 61 | 59 | 7 | 8 | 10 | ~26.01k | ~54.59k | ~59.28k |

The early cash lead of V4 is not evidence of economic strength: it corresponds
to much lower deployed productive capacity. By day 10 V4 has roughly 11 crops
and two cows, while both benchmarks have 36--38 crops and eight cows. The cash
gap turns negative by day 10 and grows rapidly afterward.

## What V5 should test (not assume)

1. **Staged productive-capacity hypothesis.** High terminal reward may require
   a larger early crop base plus an earlier animal ramp than V4. Test multiple
   capacity schedules rather than hard-coding the benchmark counts.
2. **Capital deployment hypothesis.** Holding cash for a simple reserve may be
   inferior to deploying it into seeds/animals when a route has enough task
   capacity to maintain them. This is conditional on execution feasibility.
3. **Temporal-control hypothesis.** Static totals (`target_plots=11`,
   `target_cows=7`) are insufficient. V5 needs explicit stage targets and
   release gates, e.g. bootstrap crop target, day-7 production target,
   animal ramp target, and a cash/maintenance gate for each transition.
4. **Joint capacity hypothesis.** Random high-asset routes failed in V4, so
   greater asset count alone is not the answer. Search must co-vary crop
   capacity, animal ramp, worker/task capacity, feed reserve, and recovery
   timing as one staged plan.

## Proposed V5 macro genome additions

These are proposed research fields, not submission logic:

```text
bootstrap_crop_target             # desired plant count by early stage
production_crop_target            # later maintained plant target
bootstrap_crop_deadline_day
production_crop_deadline_day
animal_ramp_day_1_target          # desired herd by first ramp checkpoint
animal_ramp_day_2_target          # desired herd by second checkpoint
animal_ramp_day_1_deadline
animal_ramp_day_2_deadline
minimum_cash_for_next_ramp
maximum_maintenance_load_per_unit
```

Existing total crop/animal/land/price genes remain; the new genes specify
*when* targets should be attempted and under what execution/cash gate.

## Required self-generated experiment

Freeze E2. Generate a stratified V5 macro population that includes:

- conservative V4-like capacity schedules;
- medium staged-capacity schedules;
- high staged-capacity schedules;
- deliberately under-capacity and over-capacity controls;
- local mutations and crossovers around every capacity band.

Record terminal cash, asset trajectory, cash floor, task completion/idle facts,
and domain metadata. The first analysis asks whether V5 gains persist across
new seeds; it must not select a route merely because it visually resembles a
frozen opponent.
