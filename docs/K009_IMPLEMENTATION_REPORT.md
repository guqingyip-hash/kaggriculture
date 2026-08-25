# K-009: Evidence-driven optimization agent

Date: 2026-08-25  
Environment: `kaggle-environments==1.32.7`

## Outcome

K-009 implements all five planned foundations: reproducible submission
packaging, structured economic experiments, daily candidate-plan generation,
persistent global tasks with effect auditing, and a modern opponent/data
pipeline. The promoted upload entry is `K009_OPTIMIZATION_V5`.

This is a stronger research baseline, not evidence of medal-level performance.
The current local opponents are still authored within this repository and can
share blind spots.

## 1. Submission and reproduction safety

- `main.py` is the single promoted entry.
- `scripts/build_submission.py` includes the complete `farm_agent` package.
- The manifest records policy name, Git commit and dirty state, Python and
  environment versions, and SHA256 for every source member.
- A sibling archive SHA256 is generated and checked.
- Archive paths and member hashes are verified before extraction.
- The extracted archive is imported and executed in an isolated directory.
- The old implicit archive name was replaced by
  `submission_k009_optimization_v5.tar.gz`.

## 2. Economic mechanism discovery

`scripts/discover_mechanisms.py` writes exact environment constants,
price curves, passive Town observations, per-day trajectories, and controlled
final summaries. The full smoke matrix used seed 24400, both seats, and 40
games:

| Mechanism slice | Best observed configuration | Mean score |
|---|---|---:|
| Single crop | melon | 30356.0 |
| Daily hands | 8 | 34646.0 |
| Target land | 3 or 4 quadrants | 34730.0 |
| Sell ratio | 1.0 | 34661.5 |
| Animal chain | sheep | 36044.5 |

These are one-seed hypotheses, not promotion conclusions. In particular,
three and four land targets tied because the fourth purchase was not always
executed or recovered; that result does not prove that the fourth quadrant is
free or equally valuable.

## 3. Candidate plan generator

Each day the agent scores seven alternatives:

- deterministic V5 baseline;
- capital-conservative;
- land expansion;
- endgame liquidation;
- Town-demand response;
- market-scarcity response;
- opponent-supply hedge.

Scoring combines an explicit economic estimate with a five-day analytical
rollout. The selected plan is retained for the day to avoid policy oscillation.
The interface is ready for a learned ranker to rerank the same legal candidates.

## 4. Persistent tasks and real work

`farm_agent.tasks` adds task identity, deadline, value, path cost, continuity,
and global unit-task matching. WATER, HARVEST, DIG, and PLANT tasks survive
across hours while still valid.

The scheduler remains an operator rather than a universal default. On the
first modern-pool seed, enabling it directly on fixed V5 produced a mean score
of 25162 versus 29570 for fixed V5. This rejects the assumption that a larger
non-PASS rate is automatically better.

`farm_agent.effect_audit` checks requested actions against the next observed
state. A two-game smoke run confirmed direct-work success rates of 99.62% and
99.52%. Profit and deadlines remain the optimization objective.

## 5. Modern opponent pool and dataset

The pool now includes nine strategies: four current frozen local opponents,
hold/release selling, global-task V5, Town demand, market scarcity, and the
optimization candidate. Evaluation stores opponent source fingerprints.

The full dataset smoke run used seed 24500, all nine opponents, and both seats:

- 18 episodes;
- 540 daily decision rows;
- 240 train, 240 validation, and 60 strict test rows;
- state, candidates, candidate scores, selection, action, final outcome,
  seed, seat, opponent, Town signature, and environment version.

Partitions are grouped by seed, opponent, and final Town signature. This
validates the pipeline only; substantially more independent groups are needed
before fitting a model.

## Promotion comparison

Matched modern-pool validation used seeds 24300-24302, nine opponents, and both
seats. The table combines the 18-game first seed with the 36-game follow-up.

| Candidate | Games | Mean | Minimum | P10 | Non-loss |
|---|---:|---:|---:|---:|---:|
| Fixed ECONOMIC_V5 | 54 | 29087.2 | 19547 | about 20906 | 85.2% |
| K009 optimization V5 | 54 | 34041.5 | 19874 | about 31835 | 98.1% |

The aggregate mean is game-count weighted. P10 is shown conservatively from
the larger follow-up rather than incorrectly recomputed from summary values.
The optimization version also completed every game with zero agent-error turns.
It is promoted because both average and lower-tail evidence improved.

## Remaining risks

- Three seeds are not a final generalization estimate.
- Locally authored opponents may have correlated weaknesses.
- Candidate rollout is analytical, not an environment rollout.
- Task values are hand-designed and can overvalue activity.
- Town grouping needs many more distinct realizations.
- No PyTorch model has been trained or integrated yet.

The next valid step is to collect a larger grouped dataset, establish economic
heuristic regret, train a small plan ranker, and require it to beat the
analytical selector on untouched seed/opponent/Town groups.
