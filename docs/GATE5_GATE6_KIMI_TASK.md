# Gate 5 and Gate 6 — Kimi K3 execution brief

Last updated: 2026-08-25  
Status: specification only; do **not** start Gate 5 or Gate 6 until their
respective entry criteria are evidenced.  
Primary owner when active: Kimi K3

This is an engineering brief for the Kaggriculture optimization agent. It
defines two bounded gates:

- **Gate 5 — safe learned-policy integration and ablation**: integrate a
  *validated* learned plan ranker without allowing it to bypass legality,
  execution, or the established analytical planner.
- **Gate 6 — EA policy-layer optimization**: use a small evolutionary search
  to tune the planner/ranker configuration, only after Gate 5 has demonstrated
  a robust benefit.

These gates are deliberately conservative. A complicated learned controller or
an EA run that only improves a reused local seed set is not progress.

## 0. Read first and operating rules

Before editing, read in this order:

1. `docs/MULTI_MODEL_HANDOFF.md`
2. `README.md`
3. `docs/ARCHITECTURE.md`
4. `docs/K009_IMPLEMENTATION_REPORT.md`
5. `docs/DATASET_LABEL_AUDIT.md`
6. `docs/OPTIMIZATION_AGENT_INTEGRATION_ROADMAP.md`
7. this document

Then:

1. Set `Current owner: Kimi K3 — Gate X` in `docs/MULTI_MODEL_HANDOFF.md`.
2. Run `git status --short`. Preserve all pre-existing changes; this repository
   may contain unfinished Gate 2–4 work from another model.
3. Do not overwrite `main.py`, replace the promoted V5 selector, add PyTorch to
   `.venv`, commit, push, submit, or delete artifacts without explicit user
   approval.
4. Put generated datasets, checkpoints, raw results, and temporary opponents
   beneath ignored `runs/` or `reports/`, not in source control.
5. State a falsifiable hypothesis in `docs/EXPERIMENT_LOG.md` before each
   experiment. Record the exact command, revision, environment, opponents,
   seeds, seats, error turns, mean, P10, worst-20%, and report path afterward.
6. Run focused tests during development and the complete suite before handoff.

The production dependency direction remains:

```text
state -> candidate generator / analytical scorer -> learned reranker (optional)
      -> selected legal daily policy -> controller/tasks/economics -> validator
      -> final action
```

The learned component and EA may choose **among legal daily candidate plans**.
They must not directly emit raw `farmer`, `hands`, or `market` actions.

## 1. Shared evaluation protocol

Use grouped, untouched evaluation. Never judge a candidate on the same
seed/opponent/Town groups used for fitting or evolutionary selection.

Required reporting fields:

| Field | Requirement |
| --- | --- |
| Environment | `kaggle-environments==1.32.7` |
| Opponent identity | File/fingerprint or replay/behavior-clone identifier |
| Splits | Strict train, validation, and untouched test, grouped by seed, opponent family, and Town regime |
| Seats | Both seats where the environment permits |
| Metrics | mean reward, median, P10, worst-20%, win/non-loss rate, invalid turns, exceptions, timeouts |
| Comparison | Paired deltas against the named analytical V5 baseline on identical games |
| Timing | p50/p95/max per-decision inference time and full game wall time |

The existing evaluation command is the starting point, not a replacement for a
proper report:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\evaluate.py --modern-pool --seeds 3
.\.venv\Scripts\python.exe scripts\build_submission.py
```

For a promotion decision, use a larger untouched grouped set than the smoke
command. The exact opponent/seed manifest must be saved with the report.

## 2. Gate 5 — safe learned-policy integration and ablation

### Purpose

Gate 5 answers one question:

> Does a validated ranker improve choice among the existing legal daily plans
> while retaining the analytical planner as a safe fallback?

This is **not** permission to replace routing, task assignment, market-action
validation, or execution with a neural network.

### Entry criteria — all required

Do not edit production selection logic until all items below are true:

1. Gate 2 has a real counterfactual dataset with candidate-level outcomes;
   selected-plan-only trajectories are insufficient.
2. Gate 3 has a named non-neural baseline and a strictly grouped test report.
3. Gate 4 has trained a small external-PyTorch MLP or pairwise ranker and
   demonstrated improvement over the strongest Gate 3 baseline on untouched
   seed/opponent/Town groups. Training MSE alone does not count.
4. The model artifact has a manifest containing: dataset version/hash, feature
   schema/version, normalization statistics, architecture, random seed, model
   weights SHA256, and an inference smoke test.
5. CPU inference is below 50 ms p95 for one daily candidate batch, with a
   sensible max-time guard well below the one-second environment limit.

If any item is false, stop and work on the missing earlier gate; log the
blocker rather than implementing a dummy model pathway.

### Required design

Implement the smallest maintainable integration. Exact file names can follow
the existing architecture, but responsibilities must remain separate:

```text
farm_agent/model_features.py   pure state + candidate feature construction
farm_agent/learned_ranker.py   artifact loading, normalization, prediction,
                               validity / OOD / timing checks
farm_agent/strategy.py         creates legal candidates and analytical scores
farm_agent/optimization.py     chooses the policy mode and blends scores
farm_agent/telemetry.py        records selected candidate and fallback reason
```

Rules:

- Candidate generation remains in `farm_agent.strategy`; the ranker never
  invents a candidate that the rule system did not validate.
- The existing analytical score remains available for every candidate.
- Default submission mode remains the current promoted analytical policy until
  the gate is passed and the user approves promotion.
- Artifact loading must be lazy and fail closed. Missing/corrupt weights,
  schema mismatch, non-finite predictions, unexpected feature shape,
  out-of-distribution features, or time-budget risk must select the analytical
  ranking for that decision.
- Never print full observations, private data, raw weights, or paths inside the
  submitted agent. Telemetry must be compact and JSON-safe.
- The submission must work without adding PyTorch to `.venv`. If PyTorch cannot
  be bundled within Kaggle's actual submission rules, the integration is a
  local experiment only; use an export/runtime that the submission environment
  genuinely supports, or do not promote it.

### Scoring modes to implement

Use a configuration/feature flag with these modes:

| Mode | Definition | Purpose |
| --- | --- | --- |
| `analytical_only` | Current candidate ranking | Incumbent control |
| `learned_only` | Rank only by learned value, still choose only legal candidates | Ablation / failure detector |
| `blended` | `blend * normalized_learned + (1 - blend) * normalized_analytical - risk_penalty` | Proposed integration |
| `fallback` | Force analytical selector | Test and emergency control |

Normalize scores per candidate batch before blending, so a model-output scale
change cannot silently overwhelm economics. Risk terms must be explicit,
bounded configuration values; do not hide them in ad-hoc conditionals.

### Required tests

Add focused tests that do not require a GPU or a real checkpoint:

1. Feature schema produces a fixed numeric length and has no forbidden future
   fields.
2. Candidate-plan legality is unchanged by each ranking mode.
3. Missing model file, bad hash, bad schema, `NaN`, `inf`, timeout, and OOD
   each select `analytical_only` without crashing.
4. A deterministic stub ranker changes candidate ordering only in
   `learned_only` / `blended`, never action validation.
5. The legacy promoted mode returns byte-for-byte equivalent actions on an
   established fixture set.
6. Submission build, archive extraction, and import still pass.

### Gate 5 experiments

Run at minimum these ablations with identical games:

```text
A. analytical_only  (incumbent)
B. learned_only
C. blended, blend = 0.25
D. blended, blend = 0.50
E. blended, blend = 0.75
F. forced fallback  (verifies the safety path)
```

Use a validation manifest to choose one blend. Freeze it. Then run exactly one
untouched final test manifest; do not tune again after seeing it.

### Gate 5 definition of done

Gate 5 passes only if the selected blended configuration, compared pairwise
with `analytical_only` on the untouched grouped test:

- has **zero** exceptions, invalid turns, and timeouts;
- has no major opponent family below the agreed floor (default: no material
  decline; investigate any decline greater than 3 percentage points in
  non-loss rate or 5% in mean reward);
- improves both mean reward and a downside metric (P10 or worst-20%);
- has a positive paired confidence interval for the main aggregate delta;
- stays below the stated CPU time budget;
- passes full tests and deterministic submission build verification.

Otherwise, preserve the result as a negative/diagnostic experiment and leave
the analytical selector promoted.

## 3. Gate 6 — EA policy-layer optimization

### Purpose

Gate 6 answers a different question:

> Given a safe, validated candidate planner and optional ranker, can a
> budgeted evolutionary algorithm find a more robust *configuration* than
> manual tuning?

EA is a **meta-optimizer** here. It optimizes a compact genome of planner and
fusion settings. It does not evolve raw source code, individual primitive
actions, a large RNN/GRU, or a separate policy for every seed.

### Entry criteria — all required

1. Gate 5 has passed, or an explicit user-approved exception states that EA
   will optimize analytical-only settings. The default is: Gate 5 first.
2. There is a fixed, versioned candidate-plan interface and deterministic
   evaluation harness.
3. There are separated EA-train, EA-validation, and untouched EA-test manifests
   grouped by seed, opponent family, and Town regime.
4. The modern frozen pool contains strategically distinct families, not merely
   parameter clones. Record each opponent fingerprint.
5. A fixed evaluation budget is chosen before the run. Do not let one method
   consume more environment rollouts than its comparison method.

### Genome — start small

Start with 8–14 interpretable genes. Suggested first genome:

| Gene | Type / range | Meaning |
| --- | --- | --- |
| `learned_blend` | float [0, 1] | Analytical/learned fusion weight |
| `risk_weight` | float [0, 1] | Downside-risk penalty |
| `opponent_pressure_weight` | float [0, 2] | Response to public opponent supply / market pressure |
| `land_buy_threshold` | float | Minimum estimated return for land investment |
| `hire_workload_threshold` | float | Workload at which hiring becomes eligible |
| `sell_urgency_weight` | float [0, 2] | Preference for liquidity / sale timing |
| `animal_investment_threshold` | float | Required projected animal-chain margin |
| `fertilizer_margin_threshold` | float | Required projected fertilizer return |
| `planning_horizon_days` | integer small range | Daily plan evaluation horizon |
| `candidate_mix_*` | simplex / bounded floats | Weights for existing legal candidate families |
| `feature_mask_*` | optional binary | Only after continuous genome works |

Every gene must map to a named `FarmPolicy` / optimization configuration field,
have a documented unit/range, and be clamped. No magic positional tuple.

Do **not** initially include: model architecture, hidden-layer size, raw neural
weights, arbitrary code mutations, or dozens of highly correlated thresholds.

### EA algorithm and anti-overfitting controls

Implement a deterministic, simple evolutionary baseline first:

- population: 12–24;
- generations: 8–20, bounded by rollout budget;
- selection: tournament or rank-based;
- variation: bounded Gaussian mutation plus uniform/SBX-style crossover;
- elitism: retain 1–2 candidates only;
- fixed base seed for EA randomness, saved in report;
- cache every `(genome hash, evaluation-manifest hash)` result;
- evaluate every genome on the same train manifest within a generation;
- re-evaluate generation winners on EA-validation before they can become
  elites/promising candidates;
- select one finalist without looking at the untouched test manifest.

The fitness must balance expected value and robustness. A reasonable initial
form is:

```text
fitness = mean_reward
        + alpha * non_loss_rate
        - beta * max(0, baseline_p10 - candidate_p10)
        - gamma * invalid_or_timeout_rate
        - delta * per_decision_time_penalty
```

Keep coefficients fixed before an EA run and report them. A large penalty for
legality/timing failure is mandatory. Do not optimize only average coins: that
often produces brittle exploit policies.

### ETO extension — only after target-only EA works

ETO is an experiment, not an assumption. Once target-only EA is stable,
compare equal-budget conditions:

| Condition | Initialization |
| --- | --- |
| Target-only EA | Random valid genomes |
| Random-source transfer | Random historical/source genomes |
| Fixed-source transfer | Best source genome from one source task |
| Adaptive ETO | Source genomes chosen by measurable context similarity / validation benefit |

Sources may be historical Kaggle agents, public notebooks where their licenses
permit analysis/reuse, or previously learned local regimes. Semantic statements
such as “both are farming games” are not enough. Record source task, genome
mapping, target context, evaluation budget, and negative-transfer outcome.

Adaptive ETO passes only if it improves **sample efficiency** (quality at the
same target rollout count) or **held-out league robustness** over target-only
EA. If it does neither, keep the target-only result and record negative
transfer.

### Required Gate 6 tests

1. Genome encode/decode round-trip preserves every field and clamps bounds.
2. Same EA seed + same manifest gives the same genome sequence/results within
   numerical tolerance.
3. Invalid configurations cannot reach the production controller.
4. Evaluation-cache hits do not change fitness or selection order.
5. Fitness applies a decisive penalty to invalid actions, errors, and timeouts.
6. Candidate evaluation never mutates the promoted default policy.
7. A tiny smoke EA run completes under a documented local budget.

### Gate 6 experiments and selection

Run in this order:

1. **Smoke**: 4 genomes × 2 generations × tiny manifest; validate mechanics.
2. **Target-only EA**: fixed rollout budget versus manual/blended Gate 5
   configuration.
3. **Robustness selection**: retest the top 3–5 EA finalists on EA-validation
   groups and select one without test access.
4. **Untouched league test**: evaluate incumbent, Gate 5 blended policy, and
   chosen EA finalist across both seats and the withheld opponent/seed/Town
   manifest.
5. **Optional ETO comparison**: only after target-only EA is reproducible;
   compare all transfer variants at equal target evaluation budget.

### Gate 6 definition of done

Gate 6 passes only if the chosen genome:

- is reproducible from a saved genome JSON and experiment manifest;
- has zero invalid turns, exceptions, and timeouts in final testing;
- improves mean reward and one downside metric over the Gate 5 configuration
  on an untouched grouped test;
- does not substantially regress a major opponent family;
- shows a positive paired confidence interval versus the appropriate incumbent;
- is simpler or demonstrably better than manual tuning at the same evaluation
  budget;
- has a complete report including genome, fitness definition, EA seed,
  population/generation/budget, validation selection process, and final test.

If optional ETO does not beat target-only EA at equal budget, mark it as
negative transfer or no-benefit. Do not present it as an innovation merely
because source genomes were used.

## 4. Deliverables and handoff

For either gate, deliver:

1. Small, tested source changes respecting `docs/ARCHITECTURE.md`.
2. A report in `reports/` (or a committed concise summary in
   `docs/EXPERIMENT_LOG.md`) with all metrics and manifests.
3. A JSON configuration/genome artifact sufficient to reproduce the finalist.
4. Test output from the full suite and submission build verification.
5. An updated `docs/MULTI_MODEL_HANDOFF.md` record with:
   - status: passed / failed / blocked;
   - exact revision and changed files;
   - evidence and negative results;
   - promoted state (normally unchanged until user approval);
   - one recommended next action.

## 5. Copy-paste task prompt for Kimi K3

> You are the sole active code writer for Kaggriculture. First read
> `docs/MULTI_MODEL_HANDOFF.md`, `README.md`, `docs/ARCHITECTURE.md`,
> `docs/DATASET_LABEL_AUDIT.md`,
> `docs/OPTIMIZATION_AGENT_INTEGRATION_ROADMAP.md`, and
> `docs/GATE5_GATE6_KIMI_TASK.md`. Inspect `git status --short` and preserve
> existing uncommitted Gate 2–4 work. Do not commit, push, submit, delete
> files, modify the promoted default in `main.py`, or install PyTorch in
> `.venv`. Determine objectively whether Gate 4 has passed. If not, do not
> implement Gate 5/6: record the exact missing evidence and complete the
> smallest safe prerequisite instead. If Gate 4 has passed, implement **Gate
> 5 only** first: a feature-schema-checked learned plan reranker behind
> `analytical_only`, `learned_only`, `blended`, and forced `fallback` modes.
> Preserve legal candidate generation, controller, and validator. Add the
> required failure-mode tests and run the specified grouped ablation. Promote
> nothing unless the Gate 5 definition of done is met. Only after a written
> Gate 5 pass may you implement Gate 6's bounded, reproducible EA over
> interpretable policy/fusion parameters; never evolve raw neural weights or
> actions. Log every hypothesis, exact command, manifest, metrics, and negative
> result. Finish by running the full test suite and submission build, then
> update `docs/MULTI_MODEL_HANDOFF.md` and return ownership to `none`.
