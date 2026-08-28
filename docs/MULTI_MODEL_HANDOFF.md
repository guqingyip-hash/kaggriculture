# Multi-model collaboration handoff

Last updated: 2026-08-28
Current owner: none (awaiting the value-gated action-chain experiment)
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
- `.venv` change 2026-08-25: `pip` (25.0.1, via ensurepip) and the `kaggle`
  package (CLI 2.2.4) were installed for notebook pulls. They are development
  tools only; the submission build contains just `main.py` + `farm_agent/`,
  so the archive is unaffected. PyTorch remains banned from this `.venv`.
- Promoted agent: `K009_OPTIMIZATION_V5`.
- Full test suite: 122 tests passing (111 original + 5 dataset-label guards
  in `tests/test_dataset_labels.py` + 2 restore pins in
  `tests/test_env_restore.py` + 4 counterfactual-label pins in
  `tests/test_counterfactual.py`).
- Dataset label audit: complete, `docs/DATASET_LABEL_AUDIT.md`, including the
  verified env clone/restore capability (§4).
- Counterfactual labeling: collector implemented and smoke-verified; a larger
  Gate 3 batch (3 opponents × 2 seeds × 2 seats × 6 decision days) is
  running.
- Submission archive builds, hashes, safely extracts, imports, and executes.
- Modern pool: nine local/frozen strategic opponents.
- Promotion comparison: 54 games per contender, seeds 24300-24302, both seats.
- Fixed V5 weighted mean: 29087.18; non-loss: 85.2%.
- Optimization V5 weighted mean: 34041.48; non-loss: 98.1%.
- Dataset smoke: 18 episodes, 540 daily rows, grouped 240/240/60 split.
- No PyTorch model has been trained or integrated.
- Baseline frozen at commit `d42c9a4` (archive SHA256
  `f335ccaa7c4d04747262364e517a9f940f24fe0ebaf2b2b20323703d3057b4ec`,
  `git_dirty: false`). Uncommitted work after the freeze: Gate 1 test file,
  the label-audit document, ETO roadmap public-source inventory, and this
  handoff file.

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
- Three-day plan commitment was rejected on 24 matched games against frozen
  V16/V17 opponents: mean final score 27,128.25 (daily) versus 26,975.17
  (committed); see `docs/COMMITMENT_AND_EXECUTION_AUDIT_33200.md`.
- In an eight-game execution trace, 7,676 PASS actions still had work
  reachable that day. Primitive action failures were rare, so prioritize
  value-gated task completion over an unrestricted "always move" rule; see
  `docs/COMMITMENT_AND_EXECUTION_AUDIT_33200.md`.
- Value-gated action-chain ordering was safe across 20 matched games but not
  promotable: mean own-score delta +531.80, median +163.50, and margin signs
  split 10/10. Do not tune its multipliers before a reachable-PASS root-cause
  diagnostic; see `docs/COMMITMENT_AND_EXECUTION_AUDIT_33200.md`.
- Architecture audit/refactor completed on 2026-08-28; the production entry
  remains unchanged. See `docs/ARCHITECTURE_AUDIT_2026-08-28.md` before adding
  executor controls or changing experiment runners.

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

Status 2026-08-25 (Kimi): **complete.** Audit document:
`docs/DATASET_LABEL_AUDIT.md`. Verified findings: Town shops change within
every episode, so `final_town_signature` is terminal information and must stay
out of features; the executed policy differs from the recorded candidate
policy (`global_task_scheduling=True`, `persistent_task_bonus=40.0` override);
`return_from_state` is a selected-plan-only Monte-Carlo return with no
counterfactuals. Environment clone/restore is verified feasible
(bit-for-bit from `steps[:k+1]` + `info={"seed"}`; `env.clone()` drops the
seed and must not be used unpatched), so Gate 2 uses the preferred
counterfactual labeling strategy. Guards: `tests/test_dataset_labels.py`
(5 tests) and `tests/test_env_restore.py` (2 tests) — if a
kaggle-environments upgrade breaks the restore tests, re-audit before
collecting data.

- Inspect representative JSONL rows.
- Document exactly which fields are observations, heuristic estimates, actions,
  selected-plan outcomes, and unavailable counterfactuals.
- Test whether the environment can be safely cloned/restored at a daily
  decision point.
- Add tests preventing label leakage and accidental reward duplication.

Definition of done: every training target has a defensible causal or predictive
meaning.

### Completed: local inspection of the selected notebooks

The user supplied local copies under `Desktop/数学建模训练/`. They were unpacked
into a separate local reference tree, `kaggriculture-integrated-agent`, without
modifying this project's promoted agent. Kaggle authentication is no longer a
blocker for inspection.

The unpacked artifacts include both standalone agents, Shop Guard's 11
readable bundled modules and five route tapes, Moon/Mutoy/Munib expert source,
and the 720-step expert tape. License/redistribution status and target-version
performance remain unverified, so none of this code has been copied into the
maintainable project or promoted.

Findings and the evidence-gated integration sequence are recorded in
`docs/OPTIMIZATION_AGENT_INTEGRATION_ROADMAP.md`. The immediate coding gate is
still Gate 2 counterfactual data collection; static inspection does not
authorize a blind hybrid submission.

### Gate 2: collect a real training corpus

Status 2026-08-25 (Kimi): the counterfactual collector exists and is
test-pinned. `farm_agent/counterfactual.py` restores any hour-0 decision point
(`steps[:k+1]` + `info={"seed"}`), snapshots/restores `EpisodeMemory`, and
rolls each candidate plan to episode end with the production execution
overrides (commit semantics: no re-selection inside a branch).
`scripts/generate_counterfactual_dataset.py` emits one row per
(decision point, candidate) with counterfactual return/outcome labels.
`tests/test_counterfactual.py` (4 tests) proves label completeness,
determinism under matched seed, and the return identity. A 12-decision-point
correctness batch passed (`runs/datasets/counterfactual_25000_1.jsonl`).

Semantics and caveats to preserve:

- labels are "commit this plan from this day to episode end", not
  one-day interventions;
- matched randomness is exact only for deterministic opponents — the built-in
  `random` agent resamples per branch;
- weed draws scale with empty-tile count, so divergent branches may desync
  later weed/shop draws;
- `env.clone()` loses the seed; always restore through `make(steps=, info=)`.

Remaining for the full corpus: at least 10000 daily decision rows and at
least 20 independent seed groups, covering multiple opponents, both seats,
and diverse Town states.

### Gate 3: establish non-neural baselines

Status 2026-08-25 (Kimi): the comparison harness exists
(`scripts/analyze_selector_baselines.py`): oracle upper bound, current
total-score selector, analytic-only, rollout-only, constant `baseline_v5`,
uniform-random expectation, and a pure-numpy ridge ranker trained only on
strict-train rows. Smoke result on the 12-point batch
(`reports/gate3_selector_baselines_25000.json`): the current selector's mean
regret vs the counterfactual oracle is about 4756 coins per decision point
(oracle mean 27082 vs selected 22326) — hypothesis-generating only; the
single-group batch had zero strict-train rows, so the ridge ranker could not
be evaluated. A 3-opponent × 2-seed × 2-seat batch is running to enable
out-of-sample ridge comparison.

Definition of done: a model must beat a named simple baseline, not merely fit
the training set.

Gate 3 result 2026-08-25 (Kimi): harness complete; strongest named baseline
is `constant_baseline_v5`, which beats the current analytical selector on all
three partitions of the 504-row counterfactual batch. Ridge cannot help for
structural reasons (state features are constant within a decision point, so a
linear model can only re-weight the three heuristic scores). Oracle headroom
is roughly 5-8k coins per decision point. Report:
`reports/gate3_selector_baselines_25100.json`.

### Gate 4: PyTorch learning exercise

Status 2026-08-25 (Kimi): **rejected at current data scale.** Training
pipeline works end to end in the `kaggriculture-ml` Conda env (torch
2.13.0+cpu; CUDA build abandoned for size — CPU is sufficient at this model
scale and matches competition inference). Residual MLP 35-64-32-1 with
standardized target: validation regret 4614.9 (beats current 5904.5) but test
regret 9971.5 (loses to current 7708.8 and to constant baseline 5583.7);
pairwise accuracy 0.5532 vs current 0.5570; train regret 161.7 = textbook
overfit on 42 train rows / 6 decision-point groups. CPU inference 0.085
ms/row, far under the 50 ms budget. Artifacts and manifest in
`runs/models/gate4_norm/`; full writeup in
`docs/SESSION_REPORT_2026-08-25_GATE234.md`. No Gate 5 integration proposed
until the corpus reaches the Gate 2 target and a model beats
`constant_baseline_v5` on untouched groups.

### Gate 4 original brief (kept for reference)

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
> `docs/ARCHITECTURE.md`, `docs/K009_IMPLEMENTATION_REPORT.md`,
> `docs/GOLD_MEDAL_STRATEGY.md`, `docs/ETO_TRANSFER_ROADMAP.md`, and
> `docs/OPTIMIZATION_AGENT_INTEGRATION_ROADMAP.md` completely.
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

### 2026-08-25 - Kimi - Gate 0 baseline freeze

- Owner while active: Kimi
- Objective and hypothesis: freeze a reproducible K009 baseline; hypothesis was
  that the working tree contained only today's documentation additions and no
  hidden code changes.
- Files changed: none (committed pre-existing edits: README.md,
  docs/PROJECT_PLAN.md, plus new docs/MULTI_MODEL_HANDOFF.md,
  docs/GOLD_MEDAL_STRATEGY.md, docs/ETO_TRANSFER_ROADMAP.md).
- Commands and exact reports:
  - `git diff`: documentation-only changes, confirmed coherent.
  - `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`: 111/111 OK.
  - `.\.venv\Scripts\python.exe scripts\build_submission.py`: built, hashed,
    safely extracted, isolated smoke executed.
- Tests and results: 111 tests passed; archive smoke passed with zero errors.
- Decision: baseline frozen. Commit `d42c9a4fda2a936f724295166eb8ba66019f8389`;
  archive `dist/submission_k009_optimization_v5.tar.gz`
  SHA256 `f335ccaa7c4d04747262364e517a9f940f24fe0ebaf2b2b20323703d3057b4ec`;
  manifest reports `git_commit: d42c9a4...` and `git_dirty: false`.
- Known limitations: dataset label semantics still unaudited (Gate 1).
- Uncommitted work: this handoff-log update only.
- Next recommended gate: Gate 1 dataset-label audit.

### 2026-08-25 - Kimi - ETO public-source inventory

- Owner while active: Kimi
- Objective and hypothesis: user proposed bootstrapping early learning from ETO
  plus high-scoring public Kaggle notebooks; hypothesis was that usable public
  Kaggriculture artifacts exist with identifiable licenses.
- Files changed: docs/ETO_TRANSFER_ROADMAP.md (initial public inventory table
  and three immediate uses of public-agent knowledge).
- Commands and exact reports: web search plus license fetches;
  Amey-Thakur/KAGGLE-COMPETITIONS is CC BY 4.0, deepeshumrao/kaggriculture-agent
  is MIT, jayparsana05/Kaggriculture has no license file.
- Tests and results: documentation-only change; no tests required.
- Decision: accepted as research direction; notebooks enter as ETO source tasks
  for opponent-pool enrichment, a Gate 2 imitation corpus, and Knowledge Card
  primitives.
- Known limitations: Kaggle Code tab notebooks not yet enumerated; all public
  artifacts require re-validation under kaggle-environments 1.32.7.
- Uncommitted work: this docs update and the handoff log.
- Next recommended gate: Gate 1 dataset-label audit; enumerate Kaggle Code tab
  notebooks into Knowledge Cards when network access is available.

### 2026-08-25 - Kimi - Gate 1 dataset-label audit

- Owner while active: Kimi
- Objective and hypothesis: document exactly which dataset fields are
  features, behavior, labels, and metadata; test whether the environment can
  be cloned/restored at a daily decision point; add leakage guards.
- Files changed: new `docs/DATASET_LABEL_AUDIT.md`,
  `tests/test_dataset_labels.py`, `tests/test_env_restore.py`; handoff
  updates.
- Commands and exact reports: row-structure inspection of
  `runs/datasets/k009_modern_full_24500.jsonl` (18 episodes, 540 rows);
  clone/restore probes under `.tmp/probe_*.py`; full suite 118/118.
- Tests and results: 5 label-separation guards + 2 bit-for-bit restore pins,
  all passing.
- Decision: Gate 1 complete. Gate 2 should use counterfactual labeling via
  restore (`steps[:k+1]` + `info={"seed"}`); `env.clone()` is broken (drops
  seed) and must not be used unpatched.
- Known limitations: CRN caveat — weed draws scale with empty-tile count, so
  divergent branches may desync later weed/shop draws.
- Uncommitted work: Gate 1 artifacts and handoff updates.
- Next recommended gate: pull the two public Kaggle notebooks once the user
  completes `kaggle auth login` (exact commands in the "Pending" section),
  then Gate 2 counterfactual data collection.

### 2026-08-25 - Codex - expert unpack review and integration roadmap

- Owner while active: Codex.
- Objective and hypothesis: inspect the two locally supplied expert notebooks,
  combine their transferable mechanisms with the maintainable K009 foundation
  and Lux/Kore lessons, and keep the target centered on an online Optimization
  Agent rather than an autonomous-research detour.
- Files changed: new
  `docs/OPTIMIZATION_AGENT_INTEGRATION_ROADMAP.md`; updated `README.md`,
  `docs/ETO_TRANSFER_ROADMAP.md`, and this handoff.
- Commands and exact reports: static notebook/AST extraction outside this
  repository; Shop Guard decoded to 1091 lines with 11 modules and five
  719-action routes; Public Multi-Route exposed Moon, Mutoy, Munib, and a
  720-step expert tape. No competition-strength execution was claimed.
- Tests and results: documentation-only project changes; Markdown/reference
  checks are reported with this handoff.
- Decision: preserve both agents as unpromoted frozen experts. Use shadow
  execution, proposal compatibility, counterfactual labels, and market-only
  fusion before attempting complete route switching. ETO remains an offline
  experience-reuse mechanism; the submitted Optimization Agent remains a
  bounded online planner/coordinator/executor.
- Known limitations: notebook provenance/license and environment-1.32.7
  performance are not yet verified; static inspection cannot establish
  leaderboard strength.
- Uncommitted work: the four documentation changes listed above.
- Next recommended gate: Gate 2 small-batch counterfactual rollout collector,
  plus expert proposal/shadow schema with zero-action-change validation.

### 2026-08-25 - Kimi - Gate 2 collector + Gate 3/4 first pass

- Owner while active: Kimi
- Objective and hypothesis: build the counterfactual collector proved
  feasible in Gate 1; hypothesis was that a learned ranker can reduce the
  analytical selector's regret once candidate-level labels exist.
- Files changed: new `farm_agent/counterfactual.py`,
  `scripts/generate_counterfactual_dataset.py`,
  `scripts/analyze_selector_baselines.py`, `scripts/train_plan_ranker.py`,
  `tests/test_counterfactual.py`,
  `docs/SESSION_REPORT_2026-08-25_GATE234.md`; handoff updates.
- Commands and exact reports: full suite 122/122;
  `runs/datasets/counterfactual_25000_1.jsonl` (84 rows, correctness batch);
  `runs/datasets/counterfactual_gate3_25100.jsonl` (504 rows, 3 opponents x
  2 seeds x 2 seats x 6 decision days);
  `reports/gate3_selector_baselines_25100.json`;
  `runs/models/gate4_norm/gate4_report.json` + `manifest.json`.
- Tests and results: 4 new counterfactual pins pass. Gate 3:
  `constant_baseline_v5` beats the current selector on all partitions.
  Gate 4: residual MLP rejected at current data scale (test regret 9971.5 vs
  baseline 5583.7; pairwise accuracy not improved).
- Decision: collector and baselines accepted; neural ranker rejected until
  the corpus reaches the Gate 2 target (10000 rows, 20+ seed groups).
- Known limitations: commit-semantics labels measure plan quality, not the
  re-selecting agent; CRN weed-draw caveat; CPU-only torch (CUDA wheel
  download abandoned, install later if larger models justify it).
- Uncommitted work: all Gate 2/3/4 files above (Gate 4 task contract forbids
  auto-commit; commit only on user approval).
- Next recommended gate: parallelized Gate 2 corpus collection, then a Gate
  4 retry against `constant_baseline_v5` as the named baseline.

### 2026-08-25 - Codex - Gate 2.5 selector attribution and resumable corpus runner

- Owner while active: Codex.
- Objective and hypothesis: explain where `total_score` loses to
  `constant_baseline_v5` before blindly scaling data; hypothesis was that loss
  concentrates in identifiable candidate families and decision phases.
- Files changed: new `scripts/analyze_selector_loss.py`,
  `scripts/collect_counterfactual_corpus.py`,
  `tests/test_selector_loss_analysis.py`, and
  `docs/SESSION_REPORT_2026-08-25_GATE25.md`.
- Commands and exact reports: loss analysis on the 504-row Gate 3 corpus;
  report `reports/gate25_selector_loss_25100.json`; 48-step two-seat sharded
  smoke at `runs/datasets/gate25_smoke`; report
  `reports/gate25_smoke_loss.json`; full suite 124/124.
- Tests and results: attribution tests pass; shard/merge/resume smoke passed.
  In the small 72-decision-point corpus, `capital_conservative` was selected
  40 times and lost to baseline at 92.5% of those points (mean loss 4418.73).
  This is a hypothesis for a larger corpus, not a policy promotion.
- Decision: no `main.py` change; no Gate 5/6; analysis tooling accepted.
- Known limitations: commit-plan labels; correlated local opponent pool;
  current host denies multiprocessing pipes and reclaims background children,
  so the full 1,792-row local run was not completed here. Sequential `--resume`
  collection is tested and is the required safe local path.
- Uncommitted work: all Gate 2/3/4 files plus this Gate 2.5 tooling and docs;
  commit only with user approval.
- Next recommended gate: run the documented 8-opponent, 4-seed, both-seat,
  four-day sequential corpus locally; inspect loss attribution before retraining.

### 2026-08-26 - Kimi - E2/E3 loss attribution

- Owner while active: Kimi
- Objective and hypothesis: H2 (terminal loss) and H1 (action value) from
  `docs/RESEARCH_BACKLOG.md`; hypotheses registered in
  `docs/EXPERIMENT_LOG.md` before the run.
- Files changed: new `scripts/audit_terminal.py`,
  `scripts/trace_action_value.py`, `tests/test_loss_attribution.py`,
  `docs/LOSS_ATTRIBUTION_2026-08-26.md`.
- Commands and exact reports: 8 matched episodes (seeds 27000-27001, both
  seats, modern_town_demand + modern_global_v5);
  `reports/e2_terminal_loss_27000.json`, `reports/e3_action_value_27000.json`.
- Tests and results: 6 new tests pass; full suite 147/147.
- Decision: diagnostics accepted. Measured: 13.4% of final score is
  unharvested ready crops; ~240 idle unlocked tile-days; 86% of WATER and
  80% of HARVEST requests are no-ops (redundant task claiming); 38% of moves
  wasted. Execution efficiency and capacity usage, not plan choice, set the
  current ceiling.
- Known limitations: overflow values are bounded estimates (mean-price
  valuation); pass_avoidable uses a heuristic work detector.
- Uncommitted work: the five files above.
- Next recommended gate: champion-gap analysis vs the two frozen notebook
  opponents, then task-claiming and harvest-completion fixes.

### 2026-08-26 - Codex - E4 causal-sale tooling and constrained EA scaffold

- Owner while active: Codex.
- Objective and hypothesis: turn the execution-loss audit into an evidence-led
  optimization workflow.  Hypothesis: policy configurations can be searched
  safely only when actions are represented as bounded, mapped policy fields;
  a fitted surrogate must use real rollout labels rather than proxy labels.
- Files changed: `farm_agent/counterfactual.py`, `farm_agent/tasks.py`,
  `farm_agent/policy_search.py`, E4/EA/surrogate scripts and tests, plus
  `docs/EA_POLICY_SEARCH_DESIGN.md`.
- Commands and exact reports: generated a deterministic 400-genome
  mechanism-proxy population at
  `reports/mechanistic_population_20260827_400.json`; small K012 matched
  check was inconclusive (mean +130.5, lower tail -143).  The E4 long-running
  smoke was not retained on this host because its subprocess was reclaimed
  before it wrote JSONL; the tested script is intended for a local terminal.
- Tests and results: 164 tests passed; Python compilation passed;
  `scripts/build_submission.py` built and isolated-smoke-verified
  `submission_k009_optimization_v5.tar.gz`.
- Decision: no policy promotion.  K012 remains a candidate.  The EA module is
  offline only and `main.py` remains the promoted K009 selector.
- Known limitations: mechanism proxy ranking is not a learned surrogate and
  can disagree with environment reward.  `evaluate_policy_population.py` must
  produce real Top-K rollout labels before `fit_policy_surrogate.py` is used.
- Uncommitted work: this record and all verified current research changes.
- Next recommended gate: run E4 and Top-K rollout labeling locally with a
  fixed opponent/seed/seat manifest; fit/calibrate the surrogate, then judge
  EA finalists only on untouched groups.

### 2026-08-28 - Codex - root-cause execution/capital gate

- Owner while active: Codex.
- Objective and hypothesis: turn the high-level diagnosis into falsifiable
  instrumentation and macro-route candidates.  Hypothesis: visible PASS must
  be decomposed by policy/resource/ownership before changing scheduling, and
  sustainable score growth requires an explicit cash-gated route rather than
  capacity-only parameter scaling.
- Files changed: new `farm_agent.execution_diagnostics`,
  `farm_agent.capital_ledger`, `farm_agent.stage_contract`, three audit/eval
  scripts, focused tests, and
  `docs/ROOT_CAUSE_EXECUTION_AND_CAPITAL_GATE_2026-08-28.md`.
- Commands and exact reports:
  - `scripts/audit_policy_pass_causes.py --opponents pass --seeds 1
    --start-seed 34200`; report
    `reports/policy_pass_causes_smoke_34200.json`.
  - `scripts/audit_capital_flow.py --opponents pass --seeds 1 --start-seed
    34200`; corrected report `reports/capital_flow_smoke_34200_v2.json`.
  - `scripts/evaluate_stage_routes.py --opponents pass --seeds 1
    --start-seed 34300`; report `reports/stage_routes_smoke_34300.json`.
- Tests and results: 10 new/related focused tests passed after correcting the
  day-worker snapshot bug; compilation passed.  The Kaggle package emits its
  unrelated OpenSpiel game-list warnings during import.
- Decision: no promotion.  The PASS smoke found mostly policy-excluded visible
  work (1,044) and only 13 reconstructed allocation gaps.  The frozen-pool
  smoke then rejected both static macro routes: cashflow crop 15,382.5 / mean
  margin -133,011.5; global-task livestock 13,660.5 / -136,393.5 (four games
  each, V16/V17, seed 34310, both seats, zero errors).
  A subsequent targeted existing-crop-coverage candidate was also rejected in
  a V16 seed-34400 smoke: 29,169 / 29,281 versus baseline 29,767 / 29,281,
  zero errors.  The category is diagnostically real but does not justify a
  blanket maintenance rule.
  The diagnostic was refined to distinguish partial-yield waiting from true
  exclusion; nearly all MELON cases were intentional deferred harvest.  A
  one-day-earlier-harvest candidate was rejected at V16 seed 34400, both seats:
  27,159 / 27,199 versus baseline 29,767 / 29,281, zero errors.
- Known limitations: fresh reconstruction cannot recover historical
  persistent reservations; smoke opponent is not a frozen champion pool;
  `net_cash_change` is observation, not causal profit.
- Uncommitted work: all listed files and this handoff update.  `main.py` was
  not changed.
- Next recommended gate: run the documented three-seed frozen-pool policy PASS
  and capital-flow audits.  Do not expand EA over either rejected static route;
  first identify the missing causal mechanism in the champion capital loop.

### 2026-08-28 - Codex - V16-inspired staged livestock bootstrap

- Owner while active: Codex.
- Objective and hypothesis: convert the observable frozen V16 opening into a
  legal, non-replay macro-policy and test whether staged livestock investment
  improves competitive margin.  Hypothesis: 1C/1S at day 0, COW additions on
  days 5--8, feed/care/fertilizer service, and cash-gated land can repair part
  of the capital-compounding gap without changing the default Agent.
- Files changed: `farm_agent/strategy.py`, `farm_agent/optimization.py`, new
  `experiment_agents/v16_bootstrap_livestock.py`,
  `scripts/run_v16_bootstrap_ablation.py`, and focused tests.  `main.py` is
  unchanged.
- Commands and exact reports:
  `reports/capital_flow_v16_34400.json`,
  `reports/capital_flow_main_v16_34400.json`,
  `reports/v16_bootstrap_ablation_34400.json`,
  `reports/v16_bootstrap_ablation_34401.json`, and
  `reports/v16_bootstrap_vs_v17_34400.json`.
- Tests and results: 38 focused tests passed.  Against V16 over seeds
  34400--34401, both seats: own mean score 27,708.0 -> 31,114.8 and mean
  margin -139,816.0 -> -99,095.8; zero agent-error turns, but zero wins.
  Against V17 seed 34400, both seats: own 22,151.0 -> 26,047.0 and margin
  -139,173.0 -> -95,752.5; again zero errors and zero wins.
- Decision: retain as an experimental capital-loop lead; **not promoted**.
  The result is cross-opponent directional evidence, not a sufficient sample
  nor proof that any individual V16 action is causal.
- Known limitations: only two V16 seeds and one V17 seed; frozen agents are
  stateful notebooks but run in fresh environments; V16 capital trajectory is
  descriptive and opponent-dependent.
- Uncommitted work: all files above and earlier root-cause tooling; no commit
  or remote action has been taken.
- Next recommended gate: matched component ablation for (a) staged cows,
  (b) land expansion, and (c) crop mix, then three held-out seeds per V16/V17
  before considering a compact EA genome.

### 2026-08-28 - Codex - first V16 bootstrap component smoke

- Owner while active: Codex.
- Objective and hypothesis: distinguish the causal contribution of staged cow
  additions, land expansion, and crop diversification inside the retained
  bootstrap lead.  The correct optimization target is competitive score
  difference, not own terminal cash alone.
- Files changed: parameterized `v16_bootstrap_livestock_policy`, three
  isolated component wrappers, `scripts/run_v16_bootstrap_component_ablation.py`,
  and focused tests.  Default selection and `main.py` remain unchanged.
- Commands and exact report:
  `reports/v16_bootstrap_components_v16_34400.json` (V16, seed 34400, both
  seats, four variants) and 40 focused tests passed.
- Tests and results: full bootstrap 25,665.5 own / -83,846.5 margin;
  no-cow-ramp 31,884.5 / -124,393.5; one-quadrant 31,058.0 / -98,634.0;
  wheat-only 35,268.5 / -84,821.0.  All eight games had zero agent-error
  turns.  Staged cows and expansion help competitive margin even when they
  reduce own cash; wheat-only improves own cash but needs wider validation
  because its margin is nearly tied with full bootstrap.
- Decision: reject no-cow-ramp and one-quadrant as current competitive
  directions; retain full bootstrap and wheat-only for held-out comparison.
  No submission promotion.
- Known limitations: one seed and one opponent; component interactions can
  differ outside this opening distribution.
- Next recommended gate: create just one constructive crossover, staged COW
  + expansion + wheat-led crop plan, then evaluate it versus full bootstrap
  over three unseen seeds against frozen V16 and V17.  Use the paired
  lower-tail margin as promotion criterion.

### 2026-08-28 - Codex - bootstrap finalist cross-check

- Owner while active: Codex.
- Objective and hypothesis: determine whether the wheat-led crossover beats
  the full staged bootstrap robustly, rather than selecting it from one smoke
  by its high own score or mean margin.
- Files changed: new `scripts/run_v16_bootstrap_finalist_ablation.py`; no
  default-agent change.
- Commands and exact reports:
  `reports/v16_bootstrap_finalists_v16_34401.json` and
  `reports/v16_bootstrap_finalists_v17_34401.json`, both matched both-seat
  checks with zero agent-error turns.
- Tests and results: V16: full 36,564.0 own / -114,345.0 margin; wheat-led
  19,063.0 / -86,085.0.  V17: full 25,266.0 / -90,897.0; wheat-led
  24,309.5 / -84,835.5.  On V17 the wheat-led worst margin (-91,146.0) is
  slightly worse than full's (-90,897.0), so it fails the lower-tail rule.
- Decision: neither arm promoted; retain both as labelled experimental arms.
  This is evidence against a single universal crop mix and in favour of a
  future context-conditioned selector, but the sample is far too small to
  train or hard-code one.
- Known limitations: two seats of one held-out seed per opponent, and no
  feature-conditioned arm-selection labels yet.
- Next recommended gate: collect a compact matched arm dataset over at least
  three new seeds x V16/V17, storing market inventory/prices, public crop
  counts, Town state, chosen arm, and paired margin.  First compare simple
  constant-arm baselines; only then consider a contextual selector or EA.

### 2026-08-28 - Codex - selector leakage repair and strawberry/milk smoke

- Owner while active: Codex.
- Objective and hypothesis: audit Kimi's newly logged arm features for
  decision-time validity, then causally test whether the champion's observed
  strawberry and milk revenue can be transferred as isolated route components.
- Files changed: `scripts/matched_ablation.py` now accepts an explicit
  `feature_step` and records only that observation; it no longer writes final
  Town/final-own-board fields.  Added regression coverage in
  `tests/test_matched_ablation.py`; added three isolated strawberry/milk arm
  wrappers and `scripts/run_strawberry_milk_ablation.py`.
- Commands and exact report:
  `reports/strawberry_milk_ablation_v16_34800.json`; 34 focused strategy/
  runner tests and 11 feature/label/execution tests passed during development.
- Tests and results: V16 seed 34800, both seats: wheat-led 44,657.5 own /
  -122,189.5 margin; strawberry+milk 31,875.5 / -134,593.0; strawberry-no-cow
  21,972.5 / -134,542.0; cow-no-strawberry 30,528.5 / -102,469.0.  All arms
  had zero agent-error turns.
- Decision: reject static strawberry-led arms.  Champion decomposition remains
  useful evidence, but it transfers only as a structured scheduling hypothesis,
  not an unconditional crop/animal switch.  `cow_no_strawberry` remains an
  experimental margin arm pending held-out V16/V17 validation.
- Known limitations: one V16 seed; exact champion income decomposition was
  descriptive versus `pass`, not a controlled causal account.  The old
  `v16_bootstrap_features_smoke_34700.json` contains terminal leakage and is
  display-only; it must not enter any model corpus.
- Next recommended gate: build a decision-time, matched arm collector at step
  0 for `wheat_led`, `full_bootstrap`, and `cow_no_strawberry`, run three new
  seeds against V16/V17, then compare fixed-arm lower tails.  A selector needs
  branch labels from the same step, not terminal features.

### 2026-08-28 - Codex - safe step-0 bootstrap-arm dataset smoke

- Owner while active: Codex.
- Objective and hypothesis: verify that the repaired matched-arm collector
  logs identical decision-time features for every arm under the same opening
  condition, before using it as a future selector-data source.
- Files changed: new `scripts/run_bootstrap_arm_dataset.py`; no production
  entry-point change.
- Commands and exact report: `reports/bootstrap_arm_dataset_smoke_34900.json`
  with V16/V17, one seed, both seats, and three arms.
- Tests and results: all four `(opponent, seed, seat)` groups have exactly one
  unique feature snapshot across three variants.  The feature key set is only
  `feature_step`, current Town/market, own current public board/cash, and
  opponent current public board/cash.  No final-state fields appear.  All 12
  games had zero agent errors.  In this one-seed smoke, wheat-led has best
  mean margin (-91,972.25) and P10 (-105,231.3); full is -93,626.75/-115,701;
  cow-no-strawberry earns more own cash but has -107,226.75/-113,110.
- Decision: collector schema accepted; model/selector training remains
  prohibited.  One seed is a schema smoke, not evidence of contextual arm
  choice.
- Next recommended gate: collect at least three new seeds with the same
  manifest; compare fixed-arm lower tails before adding any selector model.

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
