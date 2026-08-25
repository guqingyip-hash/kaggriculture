# Project Plan

## Research framing

Working title:

Self-adaptive Evolutionary Strategy Optimization for an Autonomous Farm Agent
in a Dynamic Competitive Environment

## Stages

| Stage | Goal | Status |
|---|---|---|
| K-001 | Environment, contract, starter, first replay | Complete |
| K-002 | Reliable rule-based wheat farm agent | Complete |
| K-003 | Multi-seed and multi-opponent evaluation harness | Complete |
| K-004 | Mixed-variable evolutionary strategy search | Complete |
| K-005 | State-dependent adaptive optimization agent | In progress |
| K-006 | Multi-agent or cell-inspired research extension | Pending |

## Evaluation metrics

- win rate;
- mean and median final coins;
- lower-tail performance;
- invalid or ineffective action rate;
- runtime per turn;
- performance across random seeds;
- performance across opponent types;
- performance in both player seats.

## Initial architecture target

1. Observation parser
2. State representation
3. Economic model
4. Task generator
5. Planner
6. Scheduler
7. Router
8. Action validator
9. Memory and logging
10. Evaluation harness

## K-002 verified environment facts

These values were checked against the locally installed Kaggriculture 0.1.0
source and schema, rather than inferred from replay output:

- positions are `[x, y]`, while tiles are read as `tiles[y][x]`;
- wheat seeds cost 10;
- wheat can first be harvested at age 2 days;
- wheat reaches its configured maximum-yield day at age 4 days;
- `DROP` is legal only at the four centre shed-access positions;
- `inventories[0]` belongs to the main farmer;
- actions are applied before market orders in each turn;
- the default board is 10x10, with 24 turns per day and 720 turns per episode.

The baseline's `harvest_age_days=4`, `target_plots=4`, and
`last_planting_day=25` are strategy choices, not hidden game rules.

## K-003 sub-stages

1. Complete: JSON experiment reports, multiple seeds, both seats, and all
   official built-in opponents (`pass`, `random`, `starter`).
2. Complete: freeze K-002 at Git revision `2bce896` and support
   challenger-vs-champion paired comparisons.
3. Complete: add controlled `wheat4`, `carrot4`, and `mixed2x2` crop policies.
4. Complete: add a fixed custom opponent pool and lower-tail statistics.
5. Complete: promote `mixed2x2` after an 80-game matched comparison.

## Research extensions

- evolutionary parameter and policy search;
- MAP-Elites strategy archive;
- competitive coevolution with a historical opponent pool;
- adaptive operator control;
- decentralized farm-hand task allocation;
- cell-inspired homeostasis, stress response, and resource allocation.

## K-005 worker-mechanism facts

- `HIRE` is a market order, processed after the current turn's unit actions;
  therefore a newly hired hand can first act on the following turn.
- Hands last for the current day only. At day end their inventories are dropped
  into the shed, the hands disappear, and `hires_today` resets to zero.
- Default daily hire prices follow `1, 1, 2, 3, 5, 8, ...`; this is a daily
  Fibonacci cost sequence, not a persistent salary.
- Each existing hand receives one independent action per turn and owns a
  separate inventory at `private.inventories[hand_index + 1]`.
- Friendly units may share a tile, so collision is legal but duplicated tasks
  can waste actions.
- Foundation complete: policy-level hire limits, cash reserve, last hiring day,
  exact hire-cost calculation, and pure hire-decision tests. Hiring remains off
  in the promoted policy until hand task allocation is implemented.

## K-005 progress

Progress: 75%.

1. Complete: verify hiring, lifecycle, inventory, and action-order rules from
   the installed environment source.
2. Complete: implement policy-level hiring controls and exact daily costs.
3. Complete: implement shared farmer/hand task assignment with reserved targets,
   shared seed budgets, and over-planting protection.
4. Complete: one-hand smoke comparison over 120 total games; the challenger
   improved both average and lower-tail results without agent errors.
5. Complete: compare zero, one, and two hands over 270 games on untouched
   seeds; two hands lead on mean, P10, and worst-20% aggregate metrics.
6. Next: add per-unit PASS rates and useful-action diagnostics, then inspect
   the two-hand policy's lowest-score games.
7. Pending: add worker parameters to the EA genome and perform promotion-grade
   validation.
8. Complete: staged 30-combination screen over crop template, worker count, and
   hiring cutoff. Results show strong crop/workforce interaction rather than a
   universally optimal hand count.
9. Next: promotion-grade matched validation of BALANCED_8/3/25 and
   FAST_8/2/25, followed by utilization diagnostics for those finalists.
10. Complete: requested-action utilization diagnostics for every finalist unit.
11. Complete: 480-game matched validation on untouched seeds; promote
    BALANCED8_THREE_HANDS after it leads mean, minimum, P10, and worst-20%
    metrics without agent errors.
12. Next: dynamic price and inventory components, followed by a joint component
    screen rather than isolated one-at-a-time promotion.

## Architecture checkpoint

The post-scheduler maintenance review is complete:

- production logic is split into models, board queries, planning, and controller
  layers under farm_agent;
- main.py is now a 56-line stable entry point and compatibility facade;
- UnitPlan replaces the previous undocumented action/target/crop tuple;
- raw observation parsing is centralized in AgentState;
- modular Git snapshots now include the exact farm_agent package from the
  selected revision, preventing future frozen opponents from importing current
  strategy code;
- all 33 tests, per-file compilation, and a full local refactor smoke match pass.

## K-004 protocol

- Genome: crop plot counts, harvest ages, planting stop days, and crop priority.
- Repair: 2 to 8 total plots, legal crop harvest windows, and harvest before the
  end of the season.
- Original smoke-search fitness: mean score difference plus 0.25 times
  score-difference P10.
- Revised robust fitness: mean score difference plus 0.5 times P10 difference
  plus 0.5 times the worst-20% mean difference.
- Training seeds and held-out seeds are disjoint.
- The current submission policy is not replaced by a smoke-search winner.
- Candidate evaluations fail immediately on captured agent stderr.

## K-004 progress

Progress: 100%.

1. Complete: mixed-variable genome, legal-value repair, crossover, mutation,
   tournament selection, elitism, and evaluation caching.
2. Complete: smoke search with disjoint training and held-out seeds.
3. Complete: freeze the smoke winner and retest it over 120 untouched-seed
   games against three frozen opponents.
4. Finding: the candidate raises win rate and mean score difference, but its
   lower-tail risk is substantially worse, so it was not promoted.
5. Complete: revise fitness to penalize P10 and worst-20% losses explicitly,
   with a unit test showing that a high-mean brittle policy ranks below a stable
   policy.
6. Complete: three independent searches produced three stronger held-out
   candidates and a recurring four-wheat-plot structure.
7. Complete: freeze the two strongest robust finalists and compare them with
   the baseline over 360 total games on untouched seeds.
8. Complete: promote finalist 3102 as `ROBUST_W4_C2`; reject the brittle 3103
   finalist and close K-004.
