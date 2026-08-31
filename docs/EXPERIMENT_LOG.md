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

## 2026-08-25 - K-003 final opponent-pool promotion test

Both policies used seeds 42 through 51, both seats, and the same four-opponent
pool: frozen K-002 wheat, frozen K-003 mixed, frozen K-003 carrot, and the
official starter. Each policy played 80 games.

| Metric | `wheat4` | `mixed2x2` |
|---|---:|---:|
| Win rate | 53.75% | 70.00% |
| Non-loss rate | 78.75% | 87.50% |
| Mean score | 5920.68 | 6018.40 |
| Mean score difference | +685.08 | +826.90 |
| Score-difference P10 | -266.0 | -75.2 |
| Worst-20% mean difference | -238.06 | -124.06 |
| Absolute-score P10 | 5646.3 | 5482.9 |
| Agent-error turns | 0 | 0 |

Decision: promote `mixed2x2` to the default `POLICY`. It is better on the
competition-oriented win, non-loss, mean-difference, and relative lower-tail
metrics. Its lower absolute-score P10 shows higher revenue variability, so the
promotion is not interpreted as dominance on every risk metric.

## 2026-08-25 - K-004 GA smoke search

This run validated the mixed-variable evolutionary pipeline; it was not a
promotion-grade search.

| Setting | Value |
|---|---|
| Population | 4 |
| Generations | 2 |
| EA seed | 2026 |
| Training seeds | 100 |
| Held-out seeds | 1000, 1001 |
| Opponents | frozen wheat, mixed, and carrot |
| Training games per evaluation | 6 |
| Held-out games per finalist | 12 |

Best smoke genome: 4 wheat plots, 4 carrot plots, wheat harvest age 2,
carrot harvest age 3, wheat stop day 20, carrot stop day 25, carrot-first.

| Result | Best genome | K-003 baseline |
|---|---:|---:|
| Held-out mean score | 7067.17 | 5593.33 |
| Held-out mean difference | +1204.25 | +249.83 |
| Held-out P10 difference | +170.0 | -315.0 |
| Held-out win rate | 100% | 50% |

Decision: keep the genome as a candidate only. The sample is too small for
promotion and was designed as a pipeline smoke test. A larger search must use
more training seeds, and its winner must be retested on a larger untouched set.

## 2026-08-25 - K-004 untouched-seed candidate validation

The GA smoke winner was frozen as `ga_smoke_candidate.py` and compared with
the current `mixed2x2` baseline on seeds 2000 through 2019. Both policies used
both seats against the same three frozen opponents, producing 120 games per
policy and 240 games in total. These seeds were not used during GA training or
the earlier smoke holdout.

| Metric | `mixed2x2` baseline | GA candidate |
|---|---:|---:|
| Games completed | 120/120 | 120/120 |
| Agent-error turns | 0 | 0 |
| Win rate | 60.00% | 75.00% |
| Non-loss rate | 76.67% | 75.00% |
| Mean score | 5938.07 | 5964.82 |
| Minimum score | 5367 | 5110 |
| Absolute-score P10 | 5480.0 | 5424.9 |
| Worst-20% mean score | 5500.50 | 5411.25 |
| Mean score difference | +213.38 | +308.07 |
| Score-difference P10 | -143.5 | -381.0 |
| Worst-20% mean difference | -176.33 | -370.83 |

Decision: do not promote. The candidate improves win rate by 15 percentage
points and mean difference by 94.69, but loses robustness on every reported
lower-tail metric. It is especially brittle against the frozen K-002 wheat
opponent, where its difference P10 is -548.2. The result validates that the EA
can discover a meaningfully different strategy, but also shows that the current
fitness underweights tail risk. Keep the candidate for analysis and use a more
robust objective plus repeated independent searches in the next K-004 step.

## 2026-08-25 - K-004 repeated robust-fitness searches

Three independent GA runs used EA seeds 3101, 3102, and 3103. Each run used a
population of 5 for 3 generations, training seeds 100 and 101, and held-out
seeds 1000 through 1002. The revised fitness was:

`mean difference + 0.5 * P10 difference + 0.5 * worst-20% mean difference`.

| EA seed | Winning genome summary | Held-out fitness | Mean diff | P10 diff | Worst-20% diff |
|---:|---|---:|---:|---:|---:|
| 3101 | W4/C4, ages 3/3, carrot-first | 504.64 | +521.39 | +42 | -75.50 |
| 3102 | W4/C2, ages 4/2, wheat-first | 845.74 | +657.61 | +263 | +113.25 |
| 3103 | W4/C4, ages 2/3, carrot-first | 913.92 | +828.67 | +111 | +59.50 |
| baseline | W2/C2, ages 4/3, wheat-first | 129.53 | +221.78 | -18 | -166.50 |

All three winners used four wheat plots, while crop allocation, harvest ages,
and priority still varied. This is evidence that the search is finding useful
structure, but not evidence of a unique optimum. Held-out results contain only
18 games per finalist and all three searches share the same train/holdout seed
sets. Decision: advance the 3102 and 3103 winners to a larger untouched-seed
matched final; do not change the submission policy yet.

## 2026-08-25 - K-004 final promotion test

The baseline and robust finalists 3102 and 3103 each played 120 games on
untouched seeds 3000 through 3019, using both seats against frozen K-002 wheat,
K-003 mixed, and K-003 carrot opponents. All 360 games completed without agent
errors.

| Metric | Baseline | Finalist 3102 | Finalist 3103 |
|---|---:|---:|---:|
| Win rate | 61.67% | 92.50% | 75.00% |
| Non-loss rate | 78.33% | 92.50% | 75.00% |
| Mean score | 6053.21 | 6494.92 | 6065.98 |
| Absolute-score P10 | 5586.0 | 5920.9 | 5405.1 |
| Worst-20% mean score | 5589.12 | 5852.54 | 5362.00 |
| Mean score difference | +204.81 | +657.66 | +372.58 |
| Score-difference P10 | -129.6 | +134.0 | -318.5 |
| Worst-20% mean difference | -226.96 | -101.79 | -335.04 |

Decision: promote finalist 3102 as `ROBUST_W4_C2`. It improves every aggregate
metric shown above relative to the baseline, including both absolute and
relative lower-tail measures. Finalist 3103 is rejected because its positive
mean hides substantially worse tail risk. K-004 is complete; later stages must
test the promoted policy against broader and stronger opponents.

## 2026-08-25 - K-005 one-hand scheduler smoke test

The promoted crop plan was held constant. The challenger hired at most one hand
at hour zero through day 25 and used a shared greedy scheduler with target
reservation and shared seed/plant budgets. Seeds 4000 through 4009, both seats,
and the three frozen opponents produced 60 games per policy.

| Metric | No hand | One hand |
|---|---:|---:|
| Win rate | 90.00% | 96.67% |
| Mean score | 6400.25 | 6922.15 |
| Absolute-score P10 | 5856.0 | 6477.3 |
| Worst-20% mean score | 5822.58 | 6428.75 |
| Mean score difference | +748.05 | +1201.23 |
| Score-difference P10 | +285.7 | +809.5 |
| Worst-20% mean difference | +105.92 | +543.58 |
| Agent-error turns | 0 | 0 |

Decision: keep the one-hand policy as a strong K-005 challenger. The gain is
consistent across mean and lower-tail metrics, but 60 games against the existing
frozen pool are not sufficient for immediate default-policy promotion. Next,
inspect task utilization and compare zero, one, and two hands on untouched
seeds before expanding the EA genome.

## 2026-08-25 - K-005 zero/one/two-hand comparison

The three policies used the same crop plan and scheduler. Only the maximum
daily hand count changed. Untouched seeds 5000 through 5014, both seats, and
three frozen opponents produced 90 games per policy and 270 games total.

| Metric | 0 hands | 1 hand | 2 hands |
|---|---:|---:|---:|
| Win rate | 95.56% | 100% | 100% |
| Mean score | 6592.22 | 6805.12 | 7295.36 |
| Minimum score | 5794 | 6019 | 5883 |
| Absolute-score P10 | 6237.2 | 6405.1 | 6690.9 |
| Worst-20% mean score | 6192.11 | 6341.78 | 6576.89 |
| Mean score difference | +816.22 | +1131.23 | +1750.71 |
| Score-difference P10 | +253.0 | +681.4 | +1197.7 |
| Worst-20% mean difference | +258.28 | +653.94 | +1172.06 |
| Agent-error turns | 0 | 0 | 0 |

Decision: two hands advance as the leading challenger. The second hand has a
large positive marginal effect on average and aggregate lower-tail metrics, so
the six-plot workload is not yet saturated. However, its minimum observed score
is lower than the one-hand minimum. Do not promote before measuring per-unit
PASS rates, useful action counts, and inspecting low-score games.

## 2026-08-25 - K-005 staged multi-component sweep

The experiment jointly varied three crop templates, zero to three hands, and
hiring cutoffs at days 15, 20, and 25. Zero-hand duplicates were removed,
leaving 30 combinations. All combinations first played six screening games on
seed 7000; the top five then played 18 games each on untouched seeds 8000
through 8002.

| Final rank | Crop template | Hands | Hire cutoff | Fitness | Mean diff | P10 diff | Mean score |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | BALANCED_8 | 3 | 25 | 4662.25 | +2546.50 | +2223 | 7937.72 |
| 2 | FAST_8 | 2 | 25 | 4291.94 | +2362.44 | +1968 | 7893.11 |
| 3 | FAST_8 | 3 | 25 | 3941.44 | +2293.44 | +1681 | 7633.94 |
| 4 | BALANCED_8 | 2 | 25 | 3506.99 | +1971.61 | +1545 | 7437.33 |
| 5 | BALANCED_8 | 3 | 20 | 3241.78 | +1822.78 | +1481 | 7218.61 |

All finalists won all 18 retest games, so the robust score and lower-tail
differences determined their order. The main finding is interaction, not a
universal best worker count: FAST_8 performs better with two than three hands,
while BALANCED_8 benefits most from three. Hiring through day 25 repeatedly
beats an otherwise similar day-20 cutoff. Decision: advance BALANCED_8/3/25 and
FAST_8/2/25 to a larger matched validation; do not promote from this small
two-stage screen.

## 2026-08-25 - K-005 utilization and promotion-grade validation

Requested-action utilization was measured over 18 games per finalist on seeds
10500 through 10502. Active means a non-PASS request; direct work includes
planting, watering, harvesting, and dropping. These are requested actions, not
environment-confirmed causal contributions.

| Policy/role | Active | PASS | Move | Direct work |
|---|---:|---:|---:|---:|
| BALANCED3 farmer | 71.94% | 28.06% | 46.07% | 25.86% |
| BALANCED3 hand 1 | 67.51% | 32.49% | 51.01% | 16.50% |
| BALANCED3 hand 2 | 61.35% | 38.65% | 46.18% | 15.17% |
| BALANCED3 hand 3 | 57.50% | 42.50% | 43.22% | 14.28% |
| FAST2 farmer | 78.68% | 21.32% | 50.02% | 28.66% |
| FAST2 hand 1 | 75.84% | 24.16% | 52.47% | 23.36% |
| FAST2 hand 2 | 70.59% | 29.41% | 48.24% | 22.34% |

Hand 3 in BALANCED3 has diminishing utilization but is not idle: 57.5% of its
opportunities request active work and 14.28% request direct production work.

The promotion test used untouched seeds 10000 through 10019, both seats, and
three frozen opponents. Each policy played 120 games.

| Metric | ROBUST0 | ROBUST2 | FAST8/2 | BALANCED8/3 |
|---|---:|---:|---:|---:|
| Win rate | 91.67% | 100% | 100% | 100% |
| Mean score | 6618.38 | 7450.91 | 7962.22 | 8113.33 |
| Minimum score | 5540 | 6470 | 6523 | 6713 |
| Score P10 | 6185.0 | 6983.3 | 7043.9 | 7336.2 |
| Worst-20% mean score | 6052.83 | 6914.62 | 7024.92 | 7269.21 |
| Mean difference | +718.21 | +1820.47 | +2300.83 | +2554.83 |
| Difference P10 | +132.7 | +1420.7 | +1544.4 | +1964.8 |
| Worst-20% mean difference | -76.96 | +1350.88 | +1514.21 | +1919.92 |

All 480 games completed without agent errors. Decision: promote
BALANCED8_THREE_HANDS as the default policy. It leads every aggregate metric,
including minimum score and lower-tail measures. Keep FAST8/2 and ROBUST2 as
distinct comparison policies for future component and opponent-pool tests.
# K-006 integrated smoke test

- Challenger: `experiment_agents/economic_goose.py`
- Opponent: built-in random
- Seeds: 12000-12001, both seats (4 games)
- Completed: 4/4; agent error turns: 0
- Mean score: 9264.75
- Minimum score: 8249.0
- Mean score difference: +9264.75

Interpretation: the integrated chain is executable, but four random-opponent
games are only a smoke test. This does not justify promotion or prove that the
goose/fertilizer/price components each add value. Component ablation and frozen
opponent evaluation are still required.

## K-006 architecture 7-9 smoke test

- Added: Router, submission Action validator, and in-process episode memory.
- Challenger: `experiment_agents/economic_goose.py`
- Opponents: `random`, `starter`
- Seeds: 12100-12101, both seats
- Games: 8/8 completed; agent error turns: 0
- Mean score: 9088.88
- Minimum score: 7484.0
- Mean score difference: +7422.25

Decision: architecture components 7-9 pass contract, regression, compilation,
and whole-episode smoke checks. Do not promote from this sample. Proceed next
to the separately requested refactor and end-to-end audit.

## Adaptive selector and final 360-game opponent-pool validation

Implemented five state-dependent profiles: the extended base policy, wheat and
carrot counter-policies, a cash-pressure recovery policy, and an endgame policy.
Three-step hysteresis prevents ordinary strategy oscillation; endgame switching
is immediate. The controller was split so one parsed observation can be used by
the observer, selector, and chosen policy without duplicate memory updates.

The final gate used `random`, `starter`, `k002_champion`, `k003_mixed`,
`k003_carrot`, `k004_robust`, `k005_fast`, `k005_balanced`, and
`k006_economic`; seeds 20000-20009; and both player seats. This produced 180
games per candidate and 360 games total.

Adaptive results: 180/180 complete, zero error turns, 180 wins, mean 10874.06,
minimum 8922, P10 9905.5, worst-20% mean 9863.03, mean difference +5404.94,
and difference P10 +2565.7.

Fixed extended results: 180/180 complete, zero error turns, 180 wins, mean
11250.74, minimum 9499, P10 10534.2, worst-20% mean 10433.56, mean difference
+5805.48, and difference P10 +3029.9.

The adaptive version loses 376.68 mean score and is also worse on every
reported lower-tail metric. It is therefore not promoted. Reports are stored
as `reports/final_adaptive_20000_20009.json` and
`reports/final_fixed_20000_20009.json`. The fixed extended policy remains the
current submission candidate.

## K-006 architecture refactor and audit

Structural changes:

- extracted all monetary decisions into `farm_agent/economics.py`;
- extracted observation parsing into `farm_agent/state.py`;
- reduced the controller to orchestration only;
- replaced parallel scheduler dictionaries with a `SchedulingLedger`;
- retained the existing `main.py` compatibility API;
- tightened the validator and added the previously omitted official
  `BUY_LAND` market action.

Audit correction: a hungry animal with no available wheat previously returned
`PASS` before collecting ready output. It now still harvests products or
collects fertilizer, while feeding remains the higher priority when wheat is
available.

Verification: 55/55 tests passed, all production and experiment modules
compiled, and Git diff checks passed. Repeating the eight-game seeds
12100-12101 smoke set produced mean 8930.38, minimum 8161, and zero error turns.
The changed trajectory comes from the audited animal behavior correction, so
this is not treated as a performance comparison or promotion result.

The promoted default `main.py` also completed a separate four-game smoke test
on seed 12200, both seats, against `random` and `starter`: 4/4 completed, zero
error turns, mean score 8405.25, and minimum score 7757. This verifies the
compatibility entry point after module extraction; the sample is not used for
strategy promotion.

## Extended-genome EA smoke search

The versioned 21-field `ExtendedGenome` preserves the original K-004 genome
while adding labour, selling, fertilizer, and goose-chain variables. A smoke
search used EA seed 7001, population 4, two generations, one training seed,
three frozen opponents, and both seats.

The discovered finalist uses W4/C4, wheat harvest age 2, carrot age 3, three
hands through day 27, immediate selling, no purchased fertilizer, and one goose.
On the single held-out seed it scored mean 11578.33 versus baseline 8936.83.

A separate untouched-seed check used seeds 15000-15002, three frozen opponents,
and both seats (18 games per policy):

| Metric | Extended finalist | Current baseline |
|---|---:|---:|
| Completed | 18/18 | 18/18 |
| Error turns | 0 | 0 |
| Mean score | 11373.11 | 8601.00 |
| Minimum score | 10894 | 7696 |
| Score P10 | 10949.3 | 7923.1 |
| Mean score difference | +5598.39 | +2892.94 |
| Difference P10 | +5184.4 | +2452.7 |

Decision: freeze as `ga_extended_smoke_7001.py` and advance it to later,
larger validation. Do not promote: the search budget and opponent diversity are
still too small, and adaptive strategy switching has not yet been tested.

## Strong-pool and submission smoke validation

Four stronger opponents were materialized directly from Git revision `5034026`:
K-004 robust, K-005 fast, K-005 balanced, and K-006 economic goose. On seed
16000 in both seats, the extended candidate completed 8/8 games with zero error
turns, won all eight, scored mean 10240.75, minimum 9556, and mean difference
+4100.75. This one-seed run validates the pool and is not a final estimate.

The public opponent observer now records money, hired hands, unlocked land,
crop counts, structure counts, animal counts, and per-turn deltas. It does not
claim access to private inventories or attribute shared market changes to a
specific player.

`submission_extended_7001.tar.gz` was built with `main.py` at archive root plus
the `farm_agent` package. Size was 0.009 MiB. Running the extracted archive
against itself for 720 turns produced 10435-10435, both DONE, with zero error
logs. The artifact is ready for a first ladder submission after source commit.

## Leaderboard feedback and staged land expansion

The first leaderboard submission scored roughly 600 while the leading entry
was roughly 3100. Replay inspection showed that the submitted agent remained in
the free NW quadrant. Source audit confirmed the official unlock order
NW -> NE -> SW -> SE and costs 1000, 2000, and 4000.

Adding `BUY_LAND` alone was harmful. A 24-plot wheat/carrot four-quadrant smoke
policy averaged only 6942.63, and an over-capitalized high-value version fell to
975.50 because land and seeds consumed the next day's labour budget. The policy
layer now has a separate operating cash reserve and staged land controls.

The current finalist prioritizes 16 melons for the large maturity payout, then
uses wheat, tomato, and strawberry; hires up to ten hands; preserves 1500 cash;
and expands through NE to SW. Against `starter`, `k005_balanced`, and
`k006_economic` on seeds 22500-22502 in both seats, it completed 18/18 games
with zero errors and 18 wins. Mean score was 28969.72, minimum 27864, P10
27880.1, and mean score difference +21959.50.

A forced four-quadrant variant is retained separately. In current tests its SE
purchase reduced score because the 4000 cost was not recovered. The next
research step is persistent quadrant assignment and utilization measurement,
not unconditional land purchase.

## Leaderboard 293.1 feedback and useful-work audit

The first public result later settled at 293.1. This confirms that local score
and leaderboard score are not numerically interchangeable; public performance
must be tracked by immutable submission revision.

Requested-action telemetry found severe overstaffing in the ten-hand land
finalist: hand 10 passed 70.9% of its turns and hands 8-9 passed roughly
67%-69%. A controlled one-seed screen produced:

| Hands | Mean score | Aggregate PASS rate |
|---:|---:|---:|
| 4 | 27724.83 | 24.4% |
| 6 | 28221.83 | 46.4% |
| 8 | 30788.83 | 45.3% |
| 10 | 28890.83 | 53.5% |

Four hands were busier but missed profitable work; activity rate alone is not
the objective. Eight hands were promoted, and `DIG` became a low-priority
useful task after harvest and watering so weeds no longer consume capacity
forever.

The eight-hand finalist was then re-evaluated against `starter`,
`k005_balanced`, and `k006_economic`, seeds 22500-22502, both seats: 18/18
complete, zero errors, mean 30071.39, minimum 28599, P10 29217.3, worst-20%
mean 29074.5, and mean difference +23493.44. Optional quadrant affinity scored
28235.72 versus the pre-affinity 28969.72 on the earlier paired policy and was
not promoted. It remains behind a policy flag for later deadline-aware work.

## K-008 economic mechanism discovery and v4

The trigger was evidence that strong players can approach 100000 coins. The
experiment therefore screened mechanisms before tuning parameters. Under one
matched first-round protocol, representative means were: wheat24 6759,
carrot24 3846, tomato16 5545, strawberry16 14201, melon16 25368,
continuous tomato/strawberry 14185, goose4 15470, cow4 26881, sheep4 27426,
v3 30171, and a high-value melon/tomato/strawberry portfolio 31491. Four-land
v3 scored only 25825 while two-land v3 scored 31498.

Combination screening on new seeds selected the two-quadrant high-value
portfolio: 33561.5 mean, 32590 minimum, and 32738.4 P10 over eight games. A
melon/sheep model reached 34788 mean but fell to 24312 and was rejected as
brittle. Adding one or two animals to the high-value portfolio also reduced
both mean and tail performance.

The opponent pool was expanded with four distinct current models: fixed
high-value, melon/sheep, same-category supply pressure, and scarcity-seeking.
They inspect only public rival money, land, crops, structures, animals, hands,
and positions; rival private inventory is unavailable. On seeds 23300-23301,
both seats, eight old/new opponents (32 games), fixed v4 scored mean 29245.94,
minimum 21307, and P10 21661.1. V3 scored mean 28366.09, minimum 24847, and P10
25864.5. Thus v4 is the higher-mean aggressive submission and v3 the safer
control.

A naive reactive v4 that swapped complete policies after detecting at least
eight rival melons was rejected: mean 27776.16 and minimum 16652. Policy
replacement stranded earlier asset commitments. Future opponent adaptation
must change marginal investment weights, not replace the whole policy midgame.

## K-008 v5 dense-portfolio challenger

V5 keeps V4's two-quadrant, eight-hand, 1500-cash-reserve operating model and
changes only the target portfolio from 16/8/8 to 20/10/10 melons, tomatoes,
and strawberries. This creates more useful planting, watering, and harvesting
work without introducing the unstable whole-policy switching rejected above.

The first screen covered five strategically different opponents. V5 scored
29530.7 mean, 23021 minimum, and won all ten games; V4 scored 26745.9 mean and
20603 minimum under the same protocol. Holding produce for fixed price ratios
and reducing the cash reserve were both substantially less stable.

The paired held-out validation used seeds 23600-23601, both seats, and eight
opponents for 32 games per candidate. Results were:

| Candidate | Wins | Mean | Minimum | P10 | Worst 20% mean | Error turns |
|---|---:|---:|---:|---:|---:|---:|
| V4 high-value 16/8/8 | 30/32 | 29738.59 | 17932 | 21144.2 | 20423.57 | 0 |
| V5 dense 20/10/10 | 32/32 | 31741.22 | 21138 | 23072.8 | 23198.00 | 0 |

V5 improved mean by 2002.63, minimum by 3206, P10 by 1928.6, and worst-tail
mean by 2774.43. It is therefore promoted as the aggressive V5 submission;
V4 remains a useful independent leaderboard control because hidden-opponent
results can differ from the local frozen pool.

## Hourly execution audit

A seed-23800 trace against `starter` confirmed severe opening overstaffing in
V5. Day 0 hired eight hands and bought land before seeds, leaving enough
spendable cash for only five melon seeds. It requested useful non-PASS actions
in 24 of 208 unit opportunities and had 20 fully idle hours. Days 1-6 each used
only 12 of 208 opportunities and had 18 fully idle hours while still paying for
eight hands. The scheduler already emits one simultaneous action per unit; the
root cause is workload/capital mismatch, not a single-unit action contract.

An experimental V6 added workload-based hiring and capacity-gated land buying.
On the trace its requested-action rate rose from 54.9% to 81.5%, but score fell
from 36438 for the untouched V5 to 30194. Separate ablations also lost score.
Therefore requested movement is not accepted as productive utilization. V5
was restored unchanged. V6 remains experimental, and the next execution metric
must confirm state-changing work and profit contribution. Persistent task IDs,
global assignment, market timing, and capital-aware workload generation should
be tested together before any promotion.

## K-009 optimization foundation and promotion

Submission safety now has one canonical entry and one deterministic build
path. The archive includes a source manifest, Git/environment metadata,
per-member hashes, a sibling archive hash, safe-path validation, and an
isolated extraction/import/action smoke test.

A structured mechanism matrix completed 40 games on seed 24400 in both seats.
The largest one-seed means within each controlled slice were melon 30356,
eight hands 34646, three/four target quadrants 34730, sell ratio 1.0 at
34661.5, and sheep 36044.5. These are explicitly recorded as hypotheses;
one seed is insufficient for causal or promotion claims.

The daily candidate planner generates seven portfolios and ranks them with an
economic score plus a five-day analytical rollout. A direct fixed-V5 global
task scheduler was rejected as a standalone promotion: on the first modern
pool it averaged 25162 versus 29569.61 for fixed V5. This confirms that higher
activity can destroy economic value.

Promotion validation covered nine opponents, seeds 24300-24302, both seats,
and 54 games per contender. Fixed V5 had a game-weighted mean of 29087.18,
minimum 19547, and 85.2% non-loss. Optimization V5 had a game-weighted mean of
34041.48, minimum 19874, and 98.1% non-loss. The larger 36-game follow-up gave
the optimizer P10 31834.5 and worst-20% mean 31832.38 versus fixed V5 P10
20905.5 and worst-20% mean 21250.75. Both had zero agent-error turns. The
candidate planner is therefore promoted as `K009_OPTIMIZATION_V5`.

The modern dataset smoke completed all nine opponents and both seats on seed
24500: 18 episodes and 540 daily rows, split into 240 train, 240 validation,
and 60 strict test rows by seed/opponent/Town groups. This validates data
engineering, not model generalization.

## E2/E3 loss-attribution hypotheses (2026-08-26, Kimi)

Two analysis-only experiments. Neither changes the promoted policy; both are
diagnostics whose promotion gate is "measured loss is large enough to exceed
the cost of a fix" (H2) and "effective work rate explains score variance" (H1).

H2 (terminal loss): the promoted agent loses material terminal value through
(a) harvestable-but-unharvested crops, (b) harvested-but-unsold inventory
(shed + unit inventories at season end), and (c) shed-capacity overflow
destroyed at DROP. Experiment: `scripts/audit_terminal.py` runs matched games
and decomposes the terminal gap into never-planted capacity, unharvested
value, unsold value, and overflow-destroyed value.

H1 (action value): unit-hours are dominated by movement and avoidable idle
rather than confirmed productive work, so the marginal hired hand contributes
less than its Fibonacci cost. Experiment: `scripts/trace_action_value.py`
classifies every unit-hour using TransitionAuditor-style requested-vs-
confirmed reconciliation and reports the productive share by unit role.

Falsification: if overflow + unsold + unharvested terminal value is small
relative to final score, liquidation work is deprioritized; if confirmed
productive work already occupies most unit-hours, hiring/utilization work is
deprioritized.

## Livestock annuity champion-killer family (2026-08-26, Kimi)

Added a multi-species "livestock annuity" candidate family reverse-engineered
from the champion notebooks: a mixed COW+SHEEP herd in PASTUREs living off
fertilizer/milk/wool annuity income. Champion-blueprint constants: default
8 COW + 6 SHEEP, YARN_STORE in Town → 6C/10S (sheep-heavy), milk shops
(PIZZA_SHOP/ICE_CREAM_SHOP/SMOOTHIE_SHOP) → 10C/4S (cow-heavy); animals
bought incrementally through day 11; market-bought feed WHEAT keeps roughly
a 3-day reserve (`3 * herd`); CARE on fed days and daily fertilizer
collection stay enabled.

Changes: `AnimalPlan.buy_feed`, `SellingPlan.impact_sorted`, and the
multi-species `FarmPolicy.animals` tuple (with the `animal_plans()` helper
falling back to the legacy single-species `animal`); `market_actions` buys
each species' deficit, buys feed WHEAT when `buy_feed` is set, and can sort
sell orders by descending price impact (`qty * (price(inv) - price(inv+qty))`)
when `market_inventory` is available; `plan_unit_action` generalizes the
animal cascade (place/feed/pickup/on-tile/build) across species sharing
PASTURE; `score_policy` now values each animal plan as a net annuity
(product revenue ×1.8 when cared, plus fertilizer byproduct at
`0.8 * count * days * $100`, minus purchase and feed costs).
`experiment_agents/livestock_annuity.py` rebuilds the herd spec from the
live observation each call (closed-loop Town-conditional re-selection).

Gating note: the family sits behind `allow_livestock_annuity=False` in
`generate_candidate_plans`, so the production selector (`main.py`) is
unchanged until offline evaluation justifies promoting it; the experiment
entry point forces the policy directly and does not need the flag. The
analytic score currently overvalues the family (fertilizer priced at
`0.8 * $100/day/animal` with no glut model — smoke games vs starter scored
~21-22k, on par with ECONOMIC_V5 rather than the ~119k analytic estimate),
which is the main calibration task before enabling the flag.

Follow-up (2026-08-27): the first frozen-champion evaluation was a rout —
0/12 wins, 844-35.6k mean range versus 110-173k for the champions. Replay
diagnosis ranked seven root causes: cash pinned at the operating reserve by
workload-based hiring (the herd never reached its labour cap), a one-wheat
PICKUP that starved the feed tour, an under-hiring workload estimate,
CARE/HARVEST starvation (the shed-pickup cascade fired before the on-tile
animal-service block, so units standing on fed animals walked away to fetch
wheat), no land expansion, species purchase ordering (kept as-is), and
endgame feed waste (bought WHEAT after day 28 can never repay itself).
Fixes R1-R7: `workload_based_hiring=False` so hiring runs to the
12-hand cap (R1); the WHEAT sell reserve for `buy_feed` herds is now
`3 * target` matching the feed-buy block, and liquidation day clears the
reserve to zero (R2); the shed WHEAT pickup now carries
`min(len(hungry), stored)` for the whole tour (R3); a unit standing on a
configured animal services it (HARVEST/COLLECT_FERTILIZER/CARE) before the
shed-pickup cascade, falling through when nothing is due (R4); a three-
quadrant `LandPlan` (days 2-18, $500 post-purchase floor) was added (R5);
R6 skipped; feed buys stop from day 28 (R7). Full unittest suite: 198/198
OK. Promotion still gated on the pending frozen-champion re-evaluation.

## Execution V3: audit off-by-one, correctness fixes, chain-continuity rejection (2026-08-28, Kimi)

Measurement integrity first: `scripts/trace_action_value.py` and
`scripts/audit_terminal.py` paired `steps[k].action` with the wrong
transition — the action returned for the observation at `steps[k]` is
recorded on `steps[k + 1]`. The "86% no-effect WATER / ~1,788 no-effect
MOVE" figures behind the Execution V2 task were this artifact. Corrected
pairing on a matched episode (seed 32700, vs `modern_optimization`):
water no-effect 12 of 1,602 (~0.7%), move no-effect 92 (mostly hour-23
routes erased by the day-end position reset), productive share 18.0%.
The real remaining waste is early-phase avoidable PASS (947 of 1,254 in
days 0-9: hired hands with no reachable work) and movement volume.

Correctness fixes shipped (unconditional, benefit every global-scheduling
policy): global PLANT emission now checks the `SchedulingLedger` seed
count before emitting (`farm_agent/planning.py`) — the engine atomically
rejects ALL PLANT requests for a crop when they exceed seed stock, and the
global queue could assign more PLANTs than seeds (~54 no-op PLANTs per
episode); routes that cannot reach and execute before the day-end position
reset are never assigned (`farm_agent/tasks.py`, under the existing
`require_feasible` flag). New regression tests: `tests/test_execution_v3.py`
(pairing, seed ledger, day-end feasibility). Full suite: 224/224 OK.

Chain-continuity experiment, REJECTED by matched evaluation:
`experiment_agents/execution_v3_candidate.py` enables `execution_v2`
(V2.1 + excluding carrying units from new field tasks so they finish the
HARVEST→DROP chain). Matched 12 games per arm (frozen
`notebook_public_state_multi_route` + `notebook_adaptive_shop_guard`,
seeds 27000-27002, both seats; reports
`reports/execution_v3_vs_champions_27000.json` and
`reports/execution_v21_vs_champions_27000.json`):

| Arm | Wins | Mean score | P10 | Worst-20% |
|---|---:|---:|---:|---:|
| V2.1 (+ correctness fixes) | 0/12 | 24,474.75 | 20,473.1 | 21,208.3 |
| V3 (chain continuity) | 0/12 | 18,277.83 | 17,587.0 | 17,559.0 |

V3 lost all 12 pairings (per-game delta -1,445 to -10,708). Excluding
carrying units from field work strands more value in skipped field work
than the faster DROP chain recovers — consistent with the V2.1 ablation's
warning against forced transport priority. Conclusion: chain continuity
needs value-gating (carried value vs skipped-task value), not blanket
exclusion; the candidate stays experimental and unpromoted. `main.py`
unchanged throughout. Champions still out of reach (~119k-173k vs our
~24k): the binding constraint is strategic output per unit-hour, not
action validity.

## V16 bootstrap finalist check on held-out seeds (2026-08-28, Kimi)

Followed the staged-capital line: ran `run_v16_bootstrap_finalist_ablation.py`
(full_bootstrap vs wheat_led_bootstrap) against frozen V16/V17 on held-out
seeds 34500-34502, both seats, 12 games per arm
(`reports/v16_bootstrap_finalist_34500.json`). Zero agent-error turns, zero
wins for either arm (champions score ~150k).

Constant-baseline comparison: wheat-led leads on mean own score (38,388 vs
31,438), mean score difference (-113,725 vs -122,394), P10 difference
(-128,050 vs -147,259) and worst-20% difference (-129,845 vs -145,536).
The only reversed metric is minimum own score (22,111 vs 26,923): the
wheat-led low tail stays unstable on fresh seeds, matching the earlier
34401 observation. Per-opponent, wheat-led's margin advantage holds on both
V16 (-111,336 vs -112,028) and V17 (-116,114 vs -132,759).

Conclusion: "always wheat-led" is the better constant baseline on this
sample, but the fat low tail keeps the context-selector question open.
Neither arm is competitive; do not promote, and do not build the selector
until a feature-tagged paired dataset shows a reliable condition. Next
data need: per-game state features (market inventory/prices, Town shops,
opponent posture) joined to per-arm score differences.

## Champion income decomposition: what the 150-190k is actually made of (2026-08-28, Kimi)

Traced V16/V17 vs `pass` on seed 34500 with transition-correct pairing
(`.tmp/trace_champion_income.py`; sell quantities shed-capped, revenue valued
at pre-order prices — decomposition, not exact accounting).

V16 (8C/4S, final 180,940): STRAWBERRY 249u/≈52k, MILK 132u/≈38k,
WOOL 107u/≈23k, FERTILIZER 189u/≈15k, WHEAT 332u/≈14k, MELON 12u/≈2k.
V17 (10C/4S, final 189,222): MILK 218u/≈56k, STRAWBERRY 151u/≈36k,
WHEAT 579u/≈25k, WOOL 92u/≈22k, FERTILIZER 213u/≈16k.

Mechanism gaps vs our candidate families:

1. Strawberry is the compounding engine (ongoing, interval 2, base $120,
   $100 seed — capital-heavy day-0 deployment). Our portfolios are
   melon-led; champions treat melon as a side dish (12-25 units).
2. Milk, not fertilizer, is the animal annuity core (38-56k vs 15-16k);
   CARE-doubled production sold early before the glut.
3. All-in day-0 capital: champions spend 3,000 to <30 on day 0, survive a
   days 1-8 cash trough on early sales, reach 2 quadrants by day 8 and 3 by
   day 12, then compound exponentially (≈11k day 12 → ≈124k day 24).
4. Wheat is grown in bulk for feed AND surplus resale (332-579 units sold).

Implication: neither finalist arm (full / wheat-led bootstrap) contains the
strawberry+milk engine; the next arm hypothesis is a strawberry-led,
cow-heavy bootstrap. Not built yet — pending the constant-baseline
confirmation and the feature-tagged dataset.

## Constant-baseline confirmation, 8 seeds (2026-08-28, Kimi)

Extended the finalist check to seeds 34600-34604
(`reports/v16_bootstrap_finalist_34600.json`) and pooled with the 34500
batch: 32 paired (opponent, seed, seat) conditions. Wheat-led beats full
bootstrap in 20/32 conditions with a mean paired margin gain of +8,794
(stable across batches: +8.7k on 34500-34502, +8.9k on 34600-34604), but
12/32 conditions reverse, worst -41k. Verdict: "always wheat-led" is the
better constant baseline by mean and worst-20% difference; it does not
dominate, so the low-tail risk is real and a context selector has headroom
IF features predict the reversals. Both arms remain 0/32 in wins.

## Selector feasibility verdict: impossible at step 0, by construction (2026-08-28, Kimi)

Feature-tagged finalist dataset: 80 games (full vs wheat-led, V16/V17,
seeds 34820-34829, both seats), `reports/v16_bootstrap_features_34820.json`.
Wheat-led again leads (mean diff -91,988 vs -104,445; worst-20% -118,548
vs -139,185; better in 27/40 pairs, mean paired gain +12,457).

The decisive observation is the feature schema itself: a selector choosing
the OPENING arm may only use information observable at the decision point
(later-state features would be leakage — the shared `episode_features`
enforces this with `feature_step`). At step 0 all 80 feature vectors are
identical: base prices, no shops, no visible opponent state. The only
seed-dependent opening fact is the weed layout, which is not captured and
has no known causal link to arm choice.

Conclusions:

1. No context selector is possible for the opening-arm choice; "always
   wheat-led" is the rational constant baseline (mean +9-12k margin over
   full bootstrap across all three batches).
2. The 12-13/40 pair reversals are driven by factors that only become
   observable LATER (shop draws from day 3, market evolution, opponent
   posture). A selector therefore requires arms that share an opening and
   diverge at a later, observable decision point — a route-switch
   experiment, not an opening-arm experiment.
3. Until such mid-game arms exist, selector/EA-gene work on arm choice is
   rejected. Next mechanism-grounded lever remains the surviving skeleton:
   wheat-led + staged cows + land expansion, parameterized for constrained
   EA (livestock genome covers 10 genes; strawberry gene and market genes
   remain untested as parameters).

## Executable livestock EA smoke (2026-08-28)

Added `scripts/evolve_livestock_policy.py` as an independent experiment
entry point. `LivestockGenome` is evaluated through the real
`LivestockGenome -> livestock_policy -> FarmPolicy -> task queue ->
controller -> validator -> Kaggriculture` path. The experiment includes
mutation, crossover, repair, both-seat evaluation, multiple opponents, and a
held-out seed. It records mean score, mean margin, P10 margin, worst-20%
margin, win rate, and agent errors.

Smoke configuration: population 2, one generation, training seed 36000,
held-out seed 36100, opponents `modern_global_v5` and `modern_town_demand`.
All 20 evaluated games completed without agent errors (8 training, 4
EA-held-out, and 8 baseline comparisons).

Held-out results:

| Policy | Mean score | Mean margin | Win rate |
|---|---:|---:|---:|
| `ECONOMIC_V5` | 31,661.25 | +14,425.25 | 4/4 |
| EA livestock candidate | 15,697.50 | -13,551.25 | 0/4 |
| Fixed livestock blueprint | 18,284.25 | -14,264.00 | 0/4 |

This validates the engineering path, not the livestock hypothesis. The
animal genes are executable, but the first smoke is materially worse than the
crop baseline. Do not promote this branch. The next experiment must separate
animal marginal value from capital timing, feed cost, task contention, and
reduced crop investment using matched animal-on / animal-off arms.

## Frozen-opponent execution transfer, E7 candidate (2026-08-31)

The execution study now covers all six frozen notebook opponents, not only
V16/V17: `public_state`, `shop_guard`, `v16_premium_market`,
`v17_market_storage`, `v20_adaptive_multiroute`, and
`v21_route_portfolio`. One-seed action traces show that the strongest agents
combine a productive route with state-repair guards, logistics/market
overlays, and terminal recovery. They do not simply minimize `PASS`: V17 had
the highest traced score despite the largest avoidable-PASS share, while V16
had the highest productive-work share.

This motivated `E7_guarded_late_chain`: retain E2 through day 14, then enable
a softer value-gated chain from day 15. All 14 focused tests passed. A
12-game V20/V21 smoke produced +986 mean own-score delta versus E2, but a
-1,015.5 margin delta, so it was not promoted.

A broader matched panel then fixed one V5 macro policy and compared E2, E5,
and E7 against all six frozen opponents, both seats, seed 57120 (36 games,
zero agent errors):

| Executor | Mean own score | Own delta vs E2 | Margin delta vs E2 | Worst own delta | Productive share | Avoidable PASS |
|---|---:|---:|---:|---:|---:|---:|
| E2 | 36,675.7 | 0 | 0 | 0 | 15.54% | 16.36% |
| E5 | 48,308.3 | +11,632.7 | -11,835.8 | -9,918 | 15.74% | 17.76% |
| E7 | 36,937.5 | +261.8 | +2,229.0 | -424 | 15.87% | 18.60% |

Interpretation: E5 is strongly context-dependent and high variance; its own
economy can improve while the opponent improves even more. E7 is a much more
stable repair, but its gain is small and it increases avoidable PASS. E2
remains the default. E7 is an unpromoted candidate requiring multiple held-out
seeds and a direct task-assignment/PASS root-cause trace before any promotion.

Artifacts:

- `reports/frozen_execution_source_surfaces_57000.json`
- `reports/v5_execution_e7_smoke_57100.json`
- `reports/v5_execution_e7_all_frozen_57120.json`
