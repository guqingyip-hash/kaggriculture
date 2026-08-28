# Kaggriculture Optimization Agent integration roadmap

Last updated: 2026-08-25  
Status: architecture and evidence plan; no hybrid policy has been promoted

## 1. Objective and scope boundary

The target is a Kaggriculture **Optimization Agent**. At each decision point it
must generate legal candidate plans, estimate their long-term value and risk,
select a plan, allocate work, and execute it safely.

ETO, EA, replay imitation, and automated experiments are supporting systems:

```text
offline EA / ETO / replay learning
        -> produce experts, parameters, transfer priors, and value models
online Optimization Agent
        -> observe, propose, score, select, schedule, validate, act
Kaggriculture environment
        -> produce replays and counterfactual evidence for the next offline cycle
```

This project is not currently building an autonomous scientist. LLM semantic
analysis may propose a transfer hypothesis, but only matched target-game
experiments may accept it. The submitted agent must not require an LLM, network
access, a GPU, or online scientific experimentation.

## 2. Three planes that must remain separate

### Online decision plane

Runs inside the one-second action limit:

```text
observation
  -> canonical state encoder
  -> opponent belief and regime context
  -> candidate/expert proposals
  -> compatibility and legality checks
  -> analytical + rollout + learned/risk score
  -> coordinator
  -> task scheduler and action validator
```

### Offline optimization plane

May use large batches of games:

- counterfactual candidate rollouts;
- learned plan-value or pairwise-ranking models;
- EA for feature masks, thresholds, risk weights, horizons, and expert fusion;
- ETO for source/context selection and initialization;
- league training against frozen champions and exploiters.

### Evidence plane

Prevents plausible-looking changes from being promoted without evidence:

- immutable baseline commit and archive hash;
- matched seeds, opponents, seats, Town contexts, and environment version;
- component trigger and effect telemetry;
- mean, P10, worst-20%, win rate, error rate, and timing;
- positive, negative, or inconclusive transfer decisions;
- untouched opponent-family validation.

## 3. Newly inspected expert artifacts

The user supplied two local Kaggle notebooks. They were unpacked outside this
repository under `Desktop/数学建模训练/kaggriculture-integrated-agent`. Their
code is reference material until provenance, license, environment compatibility,
and matched performance are verified. No extracted policy has been promoted.

### Adaptive Shop Guard

Verified static structure:

- decoded standalone source: 1091 lines;
- 11 bundled modules, including state encoding, market simulation, policy
  library, sparse planning, market making, terminal handling, market impact,
  and weed repair;
- five 719-action routes: `default`, `yarn_first`, `yarn_second`,
  `yarn_third`, and `bakery_capital`;
- route selection uses observed shop positions and causal start times;
- bakery-capital selection uses asset and shop conditions;
- opponent similarity/clone detection can pre-empt market sales;
- current configuration disables `wheat_market_maker` and
  `exposure_preempt`, despite those modules being bundled;
- the outer exception handler degrades to all-PASS actions, which improves
  survival but can hide persistent internal failure.

Transferable lessons:

1. Treat replay routes as frozen macro experts, not as a universal planner.
2. Route on information observable at the decision time.
3. Separate bundled capability from enabled capability and log trigger counts.
4. Prefer targeted execution repair over abandoning a coherent macro plan.
5. Never interpret one starter/seed completion check as strength evidence.

### Adaptive Public-State Multi-Route

Verified static structure:

- three embedded experts: Moon, Mutoy, and Munib;
- a second Munib instance changes front-running market behavior;
- an early public-opponent gate may select Mutoy;
- Moon and Munib are advanced in parallel and a route is selected at their
  first meaningful divergence;
- a market-delta overlay can borrow market timing without replacing physical
  farmer/hand execution;
- the second-YARN repair explicitly avoids selecting a route before the public
  evidence needed to justify it exists;
- a public regime gate inspects visible opponent melon/cow production and
  intervenes at selected turns only when physical actions agree;
- multiple top-level `agent` definitions shadow one another; the final call
  graph bypasses one intermediate farmer-replacement wrapper.

Transferable lessons:

1. Run stateful experts in shadow so they remain synchronized before routing.
2. Prefer component-level fusion over whole-policy replacement.
3. Require compatibility invariants before combining proposals.
4. Treat causal timing and future-information leakage as hard correctness
   constraints.
5. Audit the final callable and actual call graph, not function names alone.

## 4. Existing project lessons that constrain integration

The maintainable project remains the execution and evidence foundation:

- `AgentState` owns environment schema parsing;
- planning produces explicit unit plans and reservations;
- economics owns money and market ordering;
- task queues maintain identity, deadlines, path cost, and continuity;
- validation repairs malformed actions;
- telemetry, datasets, and effect audits measure behavior without deciding it;
- candidate generation and optimization remain above the legal executor.

Prior experiments established that a higher non-PASS rate is not a profit
metric. V6 increased requested activity but reduced final money. Integration
must therefore measure useful state changes, completed task value, path waste,
capital cost, and win probability instead of forcing every unit to move.

Gate 1 also established:

- current rows contain selected-plan outcomes, not labels for unselected plans;
- `rollout_score` is a short analytic heuristic, not environment simulation;
- environment restoration from `steps[:k+1]` plus `info.seed` is reproducible;
- framework `env.clone()` loses the seed and must not be used unpatched;
- counterfactual candidate rollouts are feasible, with the documented
  same-day RNG/board-occupancy caveat.

This makes counterfactual candidate labeling the immediate enabling step for a
real Optimization Agent.

## 5. Transferable lessons from historical competitions

### Lux S3

Use:

- centralized planning with decentralized unit execution;
- opponent belief under partial observability;
- context-dependent policies rather than a permanent hard opponent label;
- vectorized self-play and held-out parameter/regime validation.

Do not transfer game-specific coordinates, actions, or reward formulas.

### Kore 2022 fifth-place rule agent

Use:

- generate many routes/plans, then score and constrain them;
- forecast delayed return, resource lock-up, opponent response, and defensive
  opportunity cost;
- balance expansion greed against short-term safety and payback time;
- maintain Alpha versus frozen Beta and reject intuitively correct changes
  when matched experiments lose;
- coordinate several units toward one timed objective when that dominates
  independent greedy actions.

### Kore replay imitation

Use:

- treat high-quality replays as state-plan supervision;
- encode spatial, scalar, categorical, and history features separately;
- learn a small candidate-value or pairwise-ranking model before attempting
  autoregressive full-plan generation.

Do not copy the scale of a roughly 200-million-row, multi-A100 training setup.
The first Kaggriculture model must be small, grouped correctly, and able to
beat non-neural baselines.

## 6. Proposed online architecture

### Canonical state

Every expert receives the same decision-time state. Raw observation parsing
must not be duplicated in expert wrappers.

### Proposal protocol

Experts do not directly overwrite one another. They emit structured proposals:

```text
expert name
component or complete-plan scope
proposed action or policy
expected value
risk and uncertainty
resource requirements
applicability assumptions
causal observation timestamp
```

Initial experts:

- Shop Guard complete-route expert;
- Moon, Mutoy, and Munib route experts;
- current analytical candidate-plan families;
- labour/land expert;
- animal-chain expert;
- market-timing and terminal-liquidation experts;
- conservative fallback.

### Coordinator

The first coordinator is non-neural and conservative:

1. keep all stateful experts synchronized in shadow mode;
2. reject malformed or causally invalid proposals;
3. select a complete incumbent plan;
4. permit component overlays only when inventory and physical-action
   assumptions are compatible;
5. preserve an analytical fallback;
6. log every proposal, rejection, intervention, and observed effect.

The learned coordinator is added only after counterfactual labels and simple
baselines exist.

## 7. ETO's limited and concrete role

ETO is an offline experience-reuse mechanism for the Optimization Agent.

Initial source and target tasks should be within Kaggriculture:

```text
source task = opponent family + Town regime + market regime + seat + phase
target task = a new combination of the same descriptors
```

Transferable objects include:

- route/expert initialization;
- strategy-genome elites;
- parameter distributions and gene linkages;
- proposal feature masks;
- value-model encoders;
- mutation, crossover, repair, and source-selection histories.

Semantic similarity is only a prior. Transfer is accepted by matched target
evidence:

```text
gain(k -> target) = target performance with k - target-only performance
```

The transfer controller should learn the probability of positive gain given
source, target, knowledge type, and context. It must retain target-native and
random offspring, cap source injection, and reduce transfer after failures.

Cross-competition ideas enter only after within-Kaggriculture transfer works.
They are converted to target-native operators such as payback-aware expansion
or opponent-aware allocation; no foreign action sequence is copied.

## 8. Implementation sequence and falsifiable gates

### I0: artifact freeze and provenance

- preserve both standalone notebook agents byte-for-byte;
- record hashes, environment version, source URL, and license status;
- build isolated smoke tests for both seats and more than one seed.

Done when both artifacts are reproducible and provenance limits are explicit.

### I1: expert adapters and shadow execution

- wrap each expert behind one proposal interface;
- advance every stateful expert on every turn;
- return the promoted V5 action unchanged while recording disagreements;
- measure runtime and state leakage.

Done when shadow mode changes zero submitted actions, has zero errors, and
stays inside the timing budget.

### I2: disagreement and component dataset

- record expert actions, component differences, route states, trigger reasons,
  and applicability context;
- separate complete-policy disagreements from market-only disagreements;
- never use final Town information as an input feature.

Done when records are replayable, schema-tested, and grouped without leakage.

### I3: Gate 2 counterfactual plan labels

- restore each selected hour-0 decision point;
- roll every candidate continuation under matched seed and opponent policy;
- record candidate-level return, win/loss, timing, and random-stream caveats;
- begin with a small correctness batch before the 10000-row target.

Done when unselected candidates have real counterfactual outcomes and restore
tests remain bit-for-bit for matched actions.

### I4: non-neural optimization coordinator

- compare heuristic, linear/ridge, and tree/ranking baselines if available;
- use win probability and downside risk, not only expected coins;
- calibrate by opponent family and Town regime.

Done when a named coordinator beats the current analytical selector on an
untouched grouped test with zero legality/timing regressions.

### I5: first safe policy fusion

- test market-only overlay before complete route switching;
- require physical-action and projected-inventory compatibility;
- compare incumbent, full switch, and component overlay.

Done when the overlay has a positive paired confidence interval and no major
opponent family deteriorates below the agreed floor.

### I6: small learned ranker

- train outside the project `.venv`;
- start with state-plus-candidate MLP or pairwise ranker;
- preserve analytical fallback and CPU inference below 50 ms;
- ablate analytical-only, learned-only, and blended scoring.

Done when the model beats the strongest non-neural baseline on untouched
seed/opponent/Town groups, not merely the training set.

### I7: EA and within-Kaggriculture ETO

- evolve feature masks, risk weights, horizons, thresholds, expert mixtures,
  and analytical/learned fusion coefficients;
- compare target-only EA, random-source transfer, fixed-source transfer, and
  adaptive ETO at equal target evaluation budgets;
- track negative transfer by source and context.

Done when adaptive ETO improves sample efficiency or held-out league
robustness over target-only EA.

### I8: league and promotion

- freeze historical champions, public agents when legally usable, behavior
  clones, and successful exploiters;
- validate both seats across at least 20 strategically distinct opponents;
- keep two complementary active submissions rather than parameter clones.

Promotion still follows the gold-readiness gates in
`docs/GOLD_MEDAL_STRATEGY.md`.

## 9. Explicit anti-goals

- no blind merge of two standalone agents;
- no claim that semantic similarity proves transfer;
- no large neural network before candidate-level labels;
- no EA whose only purpose is added complexity;
- no forced non-PASS behavior as a proxy for productivity;
- no future-information features;
- no promotion from one seed, one opponent, or one high coin score;
- no component counted as implemented unless the final call path enables it
  and telemetry proves it triggered.

## 10. Immediate next action

The next coding gate remains Gate 2, not a hybrid submission. First build a
small, verified counterfactual rollout collector using the restore mechanism
proved in Gate 1. In parallel, register the two unpacked agents as unpromoted
expert artifacts and define the proposal/shadow schema. Only after those two
foundations are tested should the first market-overlay experiment begin.
