# Multi-model collaboration handoff

Last updated: 2026-08-25  
Current owner: Kimi (Gate 0 baseline freeze)  
Project root: repository root; never write an absolute local path into source  
Promoted entry: `main.py -> K009_OPTIMIZATION_V5`

This file is the shared blackboard for Codex, Claude Code, Kimi, and any future
assistant. Read it before changing code. Update the handoff log before ending
every coding session.

## Operating protocol

1. Only one model may be the active code writer at a time.
2. Set `Current owner` and describe the active task before editing.
3. Inspect `git status --short`; preserve all unrelated and pre-existing work.
4. Read this file, `README.md`, `docs/ARCHITECTURE.md`, and
   `docs/K009_IMPLEMENTATION_REPORT.md`.
5. State the hypothesis and promotion gate before running an experiment.
6. Store generated data under ignored `runs/` or `reports/`; do not commit it
   unless the user explicitly chooses a small canonical fixture.
7. Run focused tests while developing and the full suite before handoff.
8. Do not change the promoted `main.py` entry merely because a smoke run wins.
9. Do not commit, push, submit to Kaggle, install dependencies, or delete files
   unless the user has authorized that action.
10. Before ending, append one handoff record using the template below and set
    `Current owner` back to `none`.

If two models have worked concurrently, stop and compare their diffs before
either model writes more code. Never resolve the conflict by discarding a whole
working tree.

## Source-of-truth order

When documents disagree, use this order:

1. installed Kaggriculture 1.32.7 source and schema;
2. automated tests;
3. immutable JSON experiment report with seed, seat, opponent, and version;
4. `docs/K009_IMPLEMENTATION_REPORT.md`;
5. `docs/GOLD_MEDAL_STRATEGY.md`;
6. `docs/ETO_TRANSFER_ROADMAP.md`;
7. this handoff file;
8. chat history or recollection.

## Current verified state

- Environment: `kaggle-environments==1.32.7`.
- Promoted agent: `K009_OPTIMIZATION_V5`.
- Full test suite: 111 tests passing.
- Submission archive builds, hashes, safely extracts, imports, and executes.
- Modern pool: nine local/frozen strategic opponents.
- Promotion comparison: 54 games per contender, seeds 24300-24302, both seats.
- Fixed V5 weighted mean: 29087.18; non-loss: 85.2%.
- Optimization V5 weighted mean: 34041.48; non-loss: 98.1%.
- Dataset smoke: 18 episodes, 540 daily rows, grouped 240/240/60 split.
- No PyTorch model has been trained or integrated.
- The repository currently contains uncommitted work. Do not assume a clean
  checkout and do not overwrite it.

## Architecture boundary

The low-level rule system owns legality, routing, task execution, and action
validation. The optimization layer generates and ranks higher-level plans.

```text
observation
  -> AgentState / EpisodeMemory
  -> candidate-plan generator
  -> analytical score + short rollout
  -> selected daily policy
  -> task/economic planners
  -> validator
  -> action
```

A learned model should initially rerank legal candidate plans. It should not
directly emit raw movement or market actions.

Important modules:

- `main.py`: only promoted submission entry;
- `farm_agent/strategy.py`: candidate generation and analytical ranking;
- `farm_agent/optimization.py`: daily selection and execution;
- `farm_agent/tasks.py`: persistent tasks and optional global assignment;
- `farm_agent/effect_audit.py`: requested action versus observed effect;
- `farm_agent/dataset.py`: grouped partition logic;
- `scripts/generate_dataset.py`: daily decision dataset;
- `scripts/discover_mechanisms.py`: structured economy experiments;
- `scripts/evaluate.py`: matched opponent/seed/seat evaluation;
- `scripts/build_submission.py`: canonical upload build.

Long-term competition targets, innovation claims, and the four-level
multi-agent roadmap are maintained in `docs/GOLD_MEDAL_STRATEGY.md`.
Historical-competition knowledge transfer, negative-transfer controls, and the
ETO experiment protocol are maintained in `docs/ETO_TRANSFER_ROADMAP.md`.

## Known negative results and cautions

- Higher non-PASS rate does not imply higher profit.
- Global task scheduling directly on fixed V5 reduced the first modern-pool
  mean from about 29570 to 25162.
- Workload-based hiring increased activity but reduced final score.
- Unconditional fourth-quadrant purchase did not reliably recover its cost.
- Whole-policy reactive switching stranded existing assets and was rejected.
- One-seed mechanism winners are hypotheses, not promotion evidence.
- Locally authored opponents can share correlated blind spots.
- Current analytical rollout is not an actual cloned environment rollout.
- Do not install PyTorch into this repository's `.venv`. Use the separate
  Conda environment planned by the user.

## Critical dataset limitation

The current 540-row dataset records the outcome following the selected plan.
It does not observe the true counterfactual return of every unselected
candidate. Therefore:

- do not copy one final reward onto every candidate as if it were a true label;
- do not report candidate-ranking accuracy without candidate-level labels;
- do not randomly split rows from the same seed/opponent/Town group;
- do not claim that the dataset is already sufficient for model training.

Tomorrow must first choose and implement a defensible labeling strategy:

1. preferred: clone/restore an environment state and execute alternative
   candidate continuations under matched randomness;
2. fallback: use an explicitly exploratory data-collection agent and learn
   value-to-go only for the selected candidate, with propensity/exploration
   recorded;
3. baseline control: paired whole-episode policy comparisons on identical
   seed, opponent, and seat.

## Tomorrow's execution plan

### Gate 0: freeze today's baseline

- Review `git diff` and separate unrelated pre-existing edits if necessary.
- Run all 111 tests.
- Commit only after user approval.
- Rebuild the archive after the commit so the manifest reports
  `git_dirty: false`.
- Record commit hash and archive SHA256 in the handoff log.

Definition of done: one reproducible K009 baseline that any model can check out,
test, build, and compare against.

### Gate 1: audit dataset semantics

- Inspect representative JSONL rows.
- Document exactly which fields are observations, heuristic estimates, actions,
  selected-plan outcomes, and unavailable counterfactuals.
- Test whether the environment can be safely cloned/restored at a daily
  decision point.
- Add tests preventing label leakage and accidental reward duplication.

Definition of done: every training target has a defensible causal or predictive
meaning.

### Gate 2: collect a real training corpus

- Add a training-only exploration policy; never use it as the submission entry.
- Cover multiple seeds, both seats, all modern opponents, and diverse Town
  states.
- Record policy revision, candidate set, selection probability, value-to-go,
  timing, and environment version.
- Keep train/validation/test groups disjoint by seed, opponent, and Town.

Initial target: at least 10000 daily decision rows and at least 20 independent
seed groups. This is still a baseline corpus, not a final gold-level dataset.

### Gate 3: establish non-neural baselines

- Measure the current analytical selector's outcome and candidate regret.
- Compare simple linear/ridge, tree-based if available, and constant/heuristic
  baselines before using a neural network.
- Report mean, P10, worst-20%, win rate, calibration, and inference time.

Definition of done: a model must beat a named simple baseline, not merely fit
the training set.

### Gate 4: PyTorch learning exercise

- Use a separate Conda environment outside the project `.venv`.
- Start with a small MLP plan-value or pairwise-ranking model.
- Do not begin with an RNN/GRU unless sequence ablation demonstrates value.
- Save architecture, feature schema, normalization, seed, data manifest, and
  weights hash.
- Target CPU inference below 50 ms, comfortably under the one-second limit.

### Gate 5: safe integration and ablation

- Blend learned and analytical scores behind a policy flag.
- Fall back to the analytical selector on missing features, out-of-distribution
  inputs, model errors, or timing risk.
- Ablate analytical-only, learned-only, and blended ranking.
- Do not promote unless untouched grouped tests improve mean and lower tail
  with zero errors/timeouts.

### Gate 6: EA only after the ranker baseline

Use EA for feature masks, risk coefficients, exploration schedules, planning
horizon, and analytical/model fusion weights. Do not use EA merely to make the
system more complicated or to evolve a large RNN before the data/label problem
is solved.

## Standard verification commands

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\evaluate.py --modern-pool --seeds 3
.\.venv\Scripts\python.exe scripts\build_submission.py
```

Any reported experiment must include the exact command, agent revision,
environment version, opponent list/fingerprints, seed range, seats, game count,
error turns, mean, minimum, P10, worst-20%, and report path.

## Copy-paste prompt for another coding model

> Read `docs/MULTI_MODEL_HANDOFF.md`, `README.md`,
> `docs/ARCHITECTURE.md`, `docs/K009_IMPLEMENTATION_REPORT.md`, and
> `docs/GOLD_MEDAL_STRATEGY.md`, and `docs/ETO_TRANSFER_ROADMAP.md`
> completely.
> Inspect `git status --short` and preserve unrelated work. Tell me which
> tomorrow gate you are executing and its falsifiable success criterion before
> editing. Do not change the promoted `main.py`, commit, push, install
> dependencies, or delete files without explicit approval. Run focused tests,
> then the full suite, and append a handoff record when finished.

## Handoff log

### 2026-08-25 - Codex - K-009 foundation

- Objective: implement submission safety, mechanism discovery, candidate
  planning, persistent/effect-aware tasks, and a modern data/opponent pipeline.
- Result: all five foundations implemented; optimization V5 promoted after a
  54-game-per-agent matched comparison.
- Verification: 111 tests passed; compile passed; archive isolated smoke passed.
- Artifacts: see `docs/K009_IMPLEMENTATION_REPORT.md`.
- Open risk: current candidate labels are observational for selected plans and
  do not provide true unselected-plan counterfactuals.
- Recommended next owner task: Gate 0, then Gate 1.

### Handoff template

```text
### YYYY-MM-DD - Model/tool - Short task name

- Owner while active:
- Objective and hypothesis:
- Files changed:
- Commands and exact reports:
- Tests and results:
- Decision: promoted / rejected / inconclusive
- Known limitations:
- Uncommitted work:
- Next recommended gate:
```
