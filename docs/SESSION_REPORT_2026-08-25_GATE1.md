# Session Report — 2026-08-25 — Gate 0 freeze + Gate 1 label audit

Author: Kimi
Baseline commit: `d42c9a4fda2a936f724295166eb8ba66019f8389`
Environment: `kaggle-environments==1.32.7`, Python 3.12.13

This report explains what was done in this session, why each step was taken,
and what the results mean for the next stages. It is written to be read as a
learning document, not just a changelog.

## 1. Gate 0 — freezing a reproducible baseline

### What was done

1. Claimed ownership in `docs/MULTI_MODEL_HANDOFF.md` (protocol: exactly one
   active writer at a time).
2. Reviewed `git diff`: the only modified tracked files were `README.md` and
   `docs/PROJECT_PLAN.md`, plus three new documents
   (`MULTI_MODEL_HANDOFF.md`, `GOLD_MEDAL_STRATEGY.md`,
   `ETO_TRANSFER_ROADMAP.md`). All changes were documentation from the
   previous planning session — no hidden code edits.
3. Ran the full test suite: 111/111 passed.
4. Committed the five files as `d42c9a4` (with user approval).
5. Rebuilt the submission archive. The manifest now reports
   `git_commit: d42c9a4...` and `git_dirty: false`; the archive was extracted
   into an isolated directory and executed successfully.
   Archive SHA256:
   `f335ccaa7c4d04747262364e517a9f940f24fe0ebaf2b2b20323703d3057b4ec`.

### Why it matters

Every future experiment now has an immutable reference point. When a
challenger claims an improvement, the comparison is against a specific commit
and archive hash, not against "whatever the working tree happened to contain".
This is what makes promotion gates falsifiable.

## 2. ETO public-source inventory

The user proposed bootstrapping early learning from public Kaggle notebooks
combined with ETO (evolutionary transfer optimization). Three concrete public
artifacts were located and their licenses verified:

| Source | License | Usable for |
|---|---|---|
| Amey-Thakur/KAGGLE-COMPETITIONS (Kaggriculture writeup) | CC BY 4.0 (attribution required) | strategy primitives: livestock compounding (8 cows + 4 sheep), market-order priority, Town front-running, sparse shop routing |
| deepeshumrao/kaggriculture-agent | MIT | contract-first agent design, local simulator pattern |
| jayparsana05/Kaggriculture | no license — read-only reference | observation schema documentation |

These were added to `docs/ETO_TRANSFER_ROADMAP.md` with three immediate uses:
opponent-pool enrichment (attacks the correlated-blind-spot risk of locally
authored opponents), an imitation corpus for Gate 2, and Knowledge Card
primitives. All public artifacts must be re-validated under
kaggle-environments 1.32.7 because the scarcity balance patch changed the
economy; historical margins from older versions are not comparable evidence.

### Blocked item

Two user-selected notebooks could not be pulled because the machine has no
Kaggle API credentials:

- `reyhanksatria/kaggriculture-adaptive-shop-guard`
- `yamakawanin/kaggriculture-adaptive-public-state-multi-route`

The `kaggle` package (CLI 2.2.4) was installed into the project `.venv` for
this purpose (development tool only; the submission archive contains only
`main.py` + `farm_agent/`, so the build is unaffected). Resume instructions,
including the Git Bash `kaggle.exe` permission quirk and the exact pull
commands, are recorded in `docs/MULTI_MODEL_HANDOFF.md`.

## 3. Gate 1 — dataset label-semantics audit

Full detail: `docs/DATASET_LABEL_AUDIT.md`. Summary of the reasoning and
findings:

### 3.1 Row anatomy

Each row is one daily decision (hour 0), with four field categories:
decision-time features (`state.*`), candidate records (`candidates[]`),
behavior (`selected_plan`, `action`), and post-episode outcomes
(`final_score`, `return_from_state`, `outcome`, ...). The audit documents
exactly which category each field belongs to and what it may be used for.

### 3.2 Verified findings (checked against the 540-row dataset, not assumed)

1. **Town shops change during every episode** (18/18 episodes). Therefore
   `final_town_signature` — used only as a partition axis — is terminal
   information and must never become a model feature. The decision-time
   `state.town_shops` is the legitimate feature.
2. **Executed policy ≠ recorded candidate policy.** The controller forces
   `global_task_scheduling=True` and `persistent_task_bonus=40.0` at execution
   time. Anyone reconstructing behavior from `candidates[].policy` must apply
   this override.
3. **`return_from_state` is a selected-plan-only Monte-Carlo return.** It
   conflates all later decisions, execution quality, opponent behavior, and
   randomness. It cannot label unselected candidates. Day-0 rows equal
   `final_score - 3000`; terminal money equals the reward.
4. **The `rollout_score` is not a rollout.** It is the same analytic heuristic
   with a 5-day horizon. No environment simulation is involved anywhere in
   candidate scoring.

### 3.3 Environment clone/restore — verified feasible

The decisive experiment for Gate 2's labeling strategy:

- The interpreter keeps **no hidden state**; everything lives in
  `env.steps[i][j].observation`.
- The only RNG is `random.Random((seed * 1_000_003) ^ day)`, re-derived each
  day from `env.info["seed"]` (`kaggriculture.py:869–871`). No numpy, no
  unseeded randomness on the environment side.
- `copy.deepcopy` mid-episode, full action replay, and restore from
  `steps[:k+1]` + `info={"seed"}` all reproduce continuations bit-for-bit —
  including from a saved replay JSON.
- **`env.clone()` is broken**: it drops `info`, so the seed is lost and
  trajectories diverge. Do not use it unpatched.
- CRN caveat: weed spawning consumes one RNG draw per empty tile, so branches
  that change board occupancy may desync later weed/shop draws. Recorded as a
  noise source for counterfactual comparisons.

Consequence: Gate 2 can use the **preferred** labeling strategy — snapshot
each hour-0 decision point and roll out every candidate plan to episode end
under the matched seed. This produces candidate-level counterfactual returns,
which is exactly what the current dataset lacks.

### 3.4 New tests (7)

- `tests/test_dataset_labels.py` (5): feature-key whitelist; no label or
  metadata field inside `state` (with the documented `opponent` name
  collision excluded); serialized candidates carry no outcome field (guards
  against reward duplication); deterministic per-episode partitioning;
  weakest-link strict partition.
- `tests/test_env_restore.py` (2): restore reproduces the recorded tail
  bit-for-bit; the same after a `toJSON()` round trip. If a future
  kaggle-environments upgrade breaks these, counterfactual labeling must be
  re-audited.

Full suite after this session: **118/118 passing**.

## 4. Files changed this session

- Committed in `d42c9a4`: `README.md`, `docs/PROJECT_PLAN.md`,
  `docs/MULTI_MODEL_HANDOFF.md`, `docs/GOLD_MEDAL_STRATEGY.md`,
  `docs/ETO_TRANSFER_ROADMAP.md`.
- After the freeze: `docs/ETO_TRANSFER_ROADMAP.md` (public-source inventory),
  `docs/DATASET_LABEL_AUDIT.md` (new), `tests/test_dataset_labels.py` (new),
  `tests/test_env_restore.py` (new), `docs/MULTI_MODEL_HANDOFF.md` (status,
  pending notebook-pull instructions, log entries), this report.
- `.venv`: `pip` and the `kaggle` package installed (development tools only;
  PyTorch remains banned from this venv).

## 5. What comes next

1. User runs `.\.venv\Scripts\python.exe -m kaggle.cli auth login`; then the
   two notebooks are pulled into ignored `runs/notebooks/` and their ideas
   are extracted into Knowledge Cards.
2. Gate 2: counterfactual data collection — at each hour-0 decision point,
   restore-and-rollout every candidate under the matched seed; target at
   least 10000 daily decision rows across at least 20 independent seed
   groups, with policy revision, candidate set, selection probability, and
   environment version recorded per row.
3. Gate 3: non-neural baselines must be beaten before any neural model is
   integrated.
