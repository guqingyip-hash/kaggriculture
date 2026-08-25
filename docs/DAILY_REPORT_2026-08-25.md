# Kaggriculture Daily Report — 2026-08-25

## Executive summary

Today moved the project from parameter-only tuning toward evidence-driven
agent research. V5 was produced and validated as a stronger fixed-policy
submission, but leaderboard feedback and an hourly execution audit showed that
the current agent is still a mechanical rule system. The next research target
is a hybrid optimization agent: rules guarantee legality, a planner generates
candidate plans, a learned value model ranks them, and EA optimizes the policy
and model/planner fusion.

The most important correction is that computation should not be added merely
to consume the one-second allowance. Useful planning and inference should be
added while retaining a wide timing margin.

## Completed today

### 1. V5 dense high-value submission

V5 changed the V4 crop targets from 16/8/8 to 20/10/10 melons, tomatoes, and
strawberries while retaining eight hands, two quadrants, and a 1500 cash
reserve.

Held-out paired validation used eight opponents, two unseen seeds, and both
seats, for 32 games per candidate:

| Metric | V4 | V5 |
|---|---:|---:|
| Wins | 30/32 | 32/32 |
| Mean score | 29738.59 | 31741.22 |
| Minimum score | 17932 | 21138 |
| P10 | 21144.2 | 23072.8 |
| Worst-20% mean | 20423.57 | 23198.00 |
| Agent-error turns | 0 | 0 |

V5 was packaged, extracted into an isolated directory, and executed again.
The archive smoke validation completed 4/4 games, won 4/4, and produced zero
agent-error turns. V4 and V5 are intended as two distinct ladder probes rather
than proof of gold-medal strength.

### 2. Runtime-limit audit

The official environment configuration was inspected directly:

- 720 turns per episode;
- `actTimeout = 1` second per turn;
- `remainingOverageTime = 60` seconds at episode start;
- local `runTimeout = 1200` seconds.

For a turn taking duration `d`, only `max(0, d - 1)` is deducted from the
60-second overage bank. The current rule agent normally takes about 0.000xxx
seconds per decision, leaving substantial room for lightweight planning and
model inference. The engineering target should still remain well below one
second, preferably below 50–100 ms for ordinary decisions.

### 3. Competition and medal analysis

Coin score and ladder rating were separated conceptually:

- final coins determine who wins one episode;
- ladder rating reflects repeated win/loss results;
- winning by one coin and winning by 50000 coins have the same match outcome.

The current agent's rating near 400, below the approximate initial rating of
600, is stronger evidence of weakness than any one local coin score. With more
than 2600 teams, a gold medal is approximately a top-15 objective, so fixed
crop-count tuning alone is not a credible gold strategy.

### 4. GPU and PyTorch preparation

Hardware inspection found:

- NVIDIA GeForce RTX 5060 series;
- approximately 8 GB VRAM;
- driver 596.13;
- driver support up to CUDA 13.2.

PyTorch was not installed into the Codex project. The agreed setup is to use an
existing Anaconda installation, create a separate `kaggriculture-ml`
environment, and install a CUDA-enabled PyTorch build there. Training can use
the GPU; final competition inference may be exported to a tiny CPU/NumPy or
pure-Python implementation if that is faster and safer for batch size one.

### 5. Hourly execution audit

The action contract was verified: the farmer and every hand already receive
one action in the same turn, and market orders are submitted alongside them.
The Python loop computes all unit actions before returning them; it does not
make workers act in separate game hours.

The real opening problem was exposed on V5 against `starter`, seed 23800:

- day 0 hired eight hands;
- day 0 bought land for 1000;
- the 1500 operating reserve then allowed only five melon seeds;
- day 0 used only 24 of 208 unit opportunities and had 20 completely idle
  hours;
- days 1–6 each used only 12 of 208 opportunities and had 18 completely idle
  hours while still paying for eight hands.

The root cause is workload/capital mismatch: early land and fixed maximum
hiring consume resources before enough productive assets exist.

### 6. V6 execution experiment and rejection

An isolated V6 challenger introduced:

- workload-based hiring;
- land buying only after current productive capacity is sufficiently occupied;
- a post-land seed budget.

On the audited seed, V6 raised requested-action activity from roughly 54.9% to
81.5%, but reduced final coins from 36438 to 30194. Separate hiring-only and
land-only ablations also lost score. A temporary seed-reservation change harmed
V5 and was fully reverted. V5 was rechecked at 36438 on the same seed.

Conclusion: a non-PASS action is not automatically useful. Future utilization
must distinguish requested movement, state-changing work, and profit-producing
work. V6 remains experimental and was not packaged or promoted.

### 7. Verification state

- 89 automated tests pass;
- V5 behavior was restored after the rejected scheduler experiment;
- the daily findings were added to `EXPERIMENT_LOG.md`;
- no remote Git operation was performed;
- PyTorch installation and old opponent-cache cleanup remain pending.

## Current technical diagnosis

The current system has a reliable legality and routing foundation but remains
mechanical in four ways:

1. crop portfolios are mostly fixed rather than Town- and market-conditioned;
2. hiring is governed by a cap rather than marginal profitable workload;
3. unit targets are recomputed greedily instead of managed as persistent tasks;
4. opponent observations do not yet produce a calibrated forecast of supply,
   sale timing, or strategy.

The system should not force every hired unit to move every hour. Hands disappear
and respawn at the shed each day, so purposeless positioning has no persistent
value. The correct requirement is:

> Every profitable, time-feasible task should be assigned and completed; a
> worker whose marginal contribution is negative should not be hired.

## Proposed hybrid optimization-agent architecture

The target architecture is:

1. observation parser — builds a compact state representation;
2. rule/safety layer — guarantees legal actions and protects urgent crops and
   animals;
3. economic mechanism model — estimates cash, labour, land, market, and Town
   consequences;
4. candidate-plan generator — proposes crop, animal, land, hiring, selling,
   and counter-strategy decisions;
5. persistent task scheduler — assigns units to tasks with deadlines and keeps
   assignments across hours;
6. PyTorch value/ranking model — estimates the long-term value of each legal
   candidate plan;
7. rolling planner — evaluates multiple future plans within a controlled time
   budget;
8. EA layer — optimizes features, thresholds, planner weights, risk penalties,
   and model/economic-score fusion;
9. action validator — preserves the existing zero-error boundary.

The first learned model should predict or rank `Q(state, candidate_plan)`, not
directly emit raw movement actions. Rules and the scheduler should continue to
own low-level legality.

## Tomorrow's recommended sequence

### Gate 0 — synchronize the environment

Confirm that the Anaconda training environment uses
`kaggle-environments >= 1.32.7`, because the recent tomato/carrot/egg scarcity
balance update changes the economic distribution. Old-version simulation data
must not be mixed into the training set without a version label.

### Gate 1 — finish CUDA PyTorch setup

Create/activate `kaggriculture-ml`, install CUDA-enabled PyTorch, and verify:

- `torch.cuda.is_available()` is true;
- the RTX 5060 is reported;
- a tensor operation runs on `cuda:0`.

### Gate 2 — build mechanism and trajectory data

Record daily and decision-point features including money, land, labour,
age-bucketed crops, animals, inventories, market price/inventory, unlocked Town
shops, opponent public production, actions, and final outcome. Store environment
version, seed, seat, opponent, and policy revision with every episode.

### Gate 3 — repair strategy generation before training

Add Town-aware candidate portfolios, market-impact estimates, workload-aware
but profit-gated hiring candidates, and land-investment candidates. Build an
environment-confirmed hourly audit that detects actual state changes and no-op
movement.

### Gate 4 — train a first PyTorch ranking baseline

Train a small MLP to rank legal candidate plans using held-out seeds,
opponents, and Town configurations. Evaluate ranking accuracy and regret, not
only MSE. The initial model is a learning baseline and must beat a simple
economic heuristic before integration.

### Gate 5 — integrate safely

Use the learned model only to rerank plans produced by the legal rule system.
Apply fallback rules when features are out of distribution, model confidence is
low, or inference approaches a conservative time budget.

### Gate 6 — apply EA at the right level

Use EA to optimize candidate-generation thresholds, feature masks, risk and
opponent penalties, planning horizon, and the fusion between learned value and
analytical economic value. Do not use EA merely to retune fixed plot counts.

### Gate 7 — modern opponent pool

Replace the default evaluation pool with current fixed strong, Town-aware,
market-pressure, scarcity, animal-chain, and exploit-oriented agents. Old
materialized snapshots in `runs/opponents` are reconstructible caches and can
be removed after references are migrated; Git revisions remain the source of
historical reproducibility.

## Promotion criteria for the next submission

A learned or planner-based challenger should not be submitted merely because it
uses PyTorch or consumes more compute. It must satisfy all of the following:

- zero error, invalid, and timeout turns;
- lower environment-confirmed no-op waste;
- higher paired held-out win rate than V5;
- no material collapse in P10 or worst-20% performance;
- robustness across seats, Town configurations, and modern opponent types;
- ordinary inference comfortably below the one-second limit;
- independently reproducible model weights and dataset metadata.

## End-of-day decision

V4 and V5 remain the current ladder probes. V6 is a diagnostic experiment, not
a promoted agent. Tomorrow begins the transition from a mechanical fixed-policy
agent to a data-driven hybrid optimization agent, with mechanism correctness
and held-out win rate taking priority over superficial action activity or raw
compute usage.

## K-009 completion update

The proposed hybrid foundation was implemented later the same day. The project
now has reproducible submission packaging, structured mechanism experiments,
daily candidate-plan generation, persistent tasks with observed-effect
auditing, and a nine-opponent grouped dataset pipeline.

Matched validation over three seeds, nine opponents, and both seats promoted
`K009_OPTIMIZATION_V5` over fixed V5. The canonical details, limitations, and
reproduction commands are in `K009_IMPLEMENTATION_REPORT.md`. No PyTorch
model was trained in this stage; the 540-row dataset is a pipeline smoke set,
not a sufficient training corpus.
