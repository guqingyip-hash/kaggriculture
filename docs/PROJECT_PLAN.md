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
| K-005 | State-dependent adaptive optimization agent | Complete (not promoted) |
| K-006 | Multi-agent or cell-inspired research extension | Pending |
| K-008 | Economic mechanism discovery and competitive pool | Complete (v4/v5 ready) |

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

Architecture status after the K-006 expansion:

- 7 Router: complete. Unit planners request a target; `routing.py` owns the
  deterministic shortest-path movement decision.
- 8 Action validator: complete. Every submission is normalized at the
  controller boundary, invalid unit actions degrade to `PASS`, market orders
  are schema-checked, and the official ten-order limit is enforced.
- 9 Memory and logging: complete as bounded in-process episode telemetry. It
  records price deltas, opponent money observations, and submitted operation
  counts, and resets automatically when a new episode begins. It performs no
  file, network, or console I/O during competition.
- Next: architecture refactor and a fresh end-to-end audit. This is deliberately
  separate from feature introduction so structural changes can be checked
  against the completed behavior.

Refactor status: complete. Economic planning and observation parsing are now
separate modules, the controller is an orchestration boundary, scheduler
reservations use one ledger, and the official action contract has been
re-audited. The next stage is the expanded EA genome; no policy was promoted
during refactoring.

## Extended EA genome

Status: implementation and smoke validation complete; promotion pending.

The original seven-field K-004 `Genome` remains unchanged for reproducibility.
The versioned `ExtendedGenome` adds labour, dynamic selling, fertilizer, and
goose-chain variables, with mixed integer/float/boolean/categorical crossover,
mutation, and repair. The next stage is adaptive strategy switching; the
extended smoke finalist remains an experiment wrapper rather than the default.

## First leaderboard candidate preparation

- Public opponent observer: complete for money, hands, land, crops, structures,
  and animals; private opponent shed, seeds, and inventories remain unavailable.
- Strong frozen pool: K-004 robust, K-005 fast, K-005 balanced, and K-006
  economic goose, all extracted from Git revision `5034026`.
- Reproducible multi-file submission builder: complete.
- Archive self-play validation: complete with zero error logs.
- Next gate: commit the current candidate so the leaderboard artifact has an
  immutable source revision, then submit the generated tar.gz.

## Adaptive strategy switching and final pool gate

Status: implementation and promotion-grade local validation complete.

The controller now supports policy injection without reparsing observations or
double-counting memory. The adaptive selector can switch among `EXTENDED`,
`WHEAT_COUNTER`, `CARROT_COUNTER`, `RECOVERY`, and `ENDGAME`. Ordinary switches
require three consecutive observations, while endgame liquidation switches
immediately. The selector uses only public opponent information.

Final validation used nine opponents, seeds 20000-20009, and both player seats:
180 games per candidate and 360 games in total. Both candidates completed every
game, won every game, and produced zero agent-error turns.

| Metric | Adaptive | Fixed extended |
|---|---:|---:|
| Mean score | 10874.06 | 11250.74 |
| Minimum score | 8922 | 9499 |
| Score P10 | 9905.5 | 10534.2 |
| Worst-20% mean score | 9863.03 | 10433.56 |
| Mean score difference | +5404.94 | +5805.48 |
| Difference P10 | +2565.7 | +3029.9 |

Decision: retain the adaptive mechanism as an experimental component, but do
not promote its current thresholds or profiles. The fixed extended policy wins
every aggregate and lower-tail gate, so it remains the leaderboard candidate.
The next adaptive iteration must learn or tune switch conditions from paired
data instead of relying on hand-written crop-count thresholds.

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
# K-006: economy and production-chain expansion

Status: implementation complete; challenger screening started.

The policy layer now supports four optional, composable components:

- dynamic-price selling with a price ratio, shed-pressure escape hatch, and
  forced endgame liquidation;
- fertilizer buying, carrying, routing, and application to selected crops;
- construction of the structure required by a configured animal;
- a first goose production chain: buy, pick up, place, feed, care, harvest,
  collect fertilizer, and route products back to the shed.

`ECONOMIC_GOOSE` is an experimental challenger. The promoted default remains
`BALANCED8_THREE_HANDS` until a larger multi-opponent, multi-seed evaluation
shows a robust improvement. The next experiment should ablate the components
instead of attributing the combined score to any one mechanism.

Router, validation, and episode memory are now also integrated. The combined
challenger completed an 8-game smoke test on seeds 12100-12101, in both seats
against `random` and `starter`, with zero error turns. Refactoring and full
audit remain the next stage; this smoke test is not a promotion test.

# K-009: optimization-agent foundation

Status: implementation complete; promoted for broader validation.

1. Complete: make `main.py` the single K009 optimization-V5 upload entry.
2. Complete: deterministic archive, source manifest, per-file/archive SHA256,
   environment metadata, safe extraction, and isolated execution regression.
3. Complete: structured mechanism discovery for price, crop, labour, land,
   selling, Town, and animal factors.
4. Complete: seven daily candidate plans with transparent economic and
   short-horizon scores.
5. Complete: persistent tasks, deadlines, values, path costs, continuity, and
   global assignment behind an experimental operator.
6. Complete: environment-confirmed action-effect auditing.
7. Complete: nine-member modern opponent pool with source fingerprints.
8. Complete: daily plan-ranking dataset with seed/opponent/Town group splits.
9. Complete: 54-game matched promotion comparison over three seeds and both
   seats; optimization V5 improved mean and lower-tail performance with zero
   agent errors.
10. Next gate: collect many more independent groups, train a small plan-ranking
    baseline, and test it against the analytical selector on untouched groups.

Cross-model coordination: every Codex, Claude Code, Kimi, or other assistant
session must read and update `docs/MULTI_MODEL_HANDOFF.md`. The immediate next
sequence is Gate 0 baseline freeze, Gate 1 dataset-label audit, and only then
larger data collection or PyTorch training.

ETO research track: begin with transfer across Kaggriculture opponent/Town/
market tasks, then compare target-only, random-source, fixed-source, and
adaptive transfer under equal target-game budgets. Cross-competition sources
are added one at a time after within-domain transfer and negative-transfer
controls are validated. See `docs/ETO_TRANSFER_ROADMAP.md`.

Promotion rule: generated data, higher activity, or a one-seed mechanism winner
is never sufficient by itself. The upload entry changes only after matched
mean, tail, legality, and reproducibility gates pass.
