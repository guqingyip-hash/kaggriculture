# Four-island EA and eight-worker rollout protocol

## Why the previous run is invalid for a pure macro experiment

The aborted `large_20260831` run is retained as joint `G+E` exploration data.
Its population had multiple executor profiles because the first population
build failed after writing the population file, and the old resume path skipped
the executor-repair step.  It must not be used as a causal label set for a
fixed-executor macro surrogate.

The runner now repairs and asserts the fixed executor on every resume.  A fresh
output directory is required for the next clean macro run; resuming the old
directory would mix its historical labels with new labels.

## Search topology

The next V2 population is partitioned into four logical islands:

| Island | Search bias |
| --- | --- |
| `transfer` | mechanisms and elite genomes transferred from prior labels |
| `livestock` | cows, sheep, feed reserve and compound cash flow |
| `crop_market` | crop mix, premium products, storage and liquidation timing |
| `exploration` | random, boundary and negative-control candidates |

All islands use `UnifiedPolicyGenomeV2`.  Macro rounds fix
`executor_profile=E2_transport_chain`.  Island migration copies complete
genomes in a ring; individual genes are never exchanged independently.
Duplicate genomes are allowed across islands after migration but not within a
single island.

## Parallel evaluation

The rollout collector evaluates one independent episode per process.  Worker
processes never write the output file directly.  The parent process collects
completed futures and writes one complete JSON object per line.  This keeps
JSONL resumable and avoids interleaved writes.

The recommended configuration is four logical islands and eight rollout
workers.  The eight workers are compute parallelism, not eight additional
agents.  A small 8-worker smoke must pass before a long run.

## Clean experiment gates

1. Population audit: every row has one of the four island ids and the same
   fixed executor.
2. Parallel smoke: all episodes complete, JSONL parses, no duplicate episode
   ids, and `agent_error_turns=0`.
3. Macro R1: real bootstrap labels only; no surrogate filtering before this
   bootstrap is complete.
4. Surrogate training: regression/classification/ranking is evaluated on
   held-out seeds, not only training rows.
5. Macro R2: island-local variation plus complete-genome migration, while E
   remains fixed.
6. Execution rounds: only after macro candidates are selected; then G is
   fixed and E is varied.

Example clean population and 8-worker collector commands:

```powershell
.\.venv\Scripts\python.exe scripts\build_island_population.py `
  --size 1000 `
  --seed 63300 `
  --fixed-executor E2_transport_chain `
  --output runs\two_loop\island_macro_r1\population.json

.\.venv\Scripts\python.exe scripts\collect_unified_v2_rollouts.py `
  runs\two_loop\island_macro_r1\population.json `
  --opponents pass random `
  --seeds 2 `
  --start-seed 63300 `
  --single-balanced-seat `
  --workers 8 `
  --output runs\two_loop\island_macro_r1\labels.jsonl `
  --resume
```

## Repeated autonomous outer loop

`scripts/run_island_autonomous_loop.py` wraps the four-round cycle in a
checkpointed outer loop. After cycle `N` completes, its real
`macro_r2_labels.jsonl` becomes the source bank for the next cycle's
`transfer` island. The other three islands continue independent exploration,
and every macro rollout still uses the configured eight worker processes.

The loop is resumable through `autonomous_state.json`. It pauses on a
non-continue review, an exception, or a zero-error score at the configured
120k discovery threshold. A pause is not silently overridden by an LLM.

Start a small local smoke without an API:

```powershell
.\.venv\Scripts\python.exe scripts\run_island_autonomous_loop.py `
  --output-dir runs\autonomous_smoke `
  --loop-id autonomous-smoke `
  --max-cycles 2 `
  --macro-r1 8 --macro-r2 8 `
  --execution-r1 4 --execution-r2 4 `
  --seeds 2 --start-seed 70600 `
  --opponents pass random --workers 8
```

Once the provider variables are configured, add `--review-llm`:

```powershell
$env:RESEARCH_LLM_BASE_URL = "https://provider.example/v1"
$env:RESEARCH_LLM_API_KEY = "<set locally; never commit>"
$env:RESEARCH_LLM_MODEL = "model-name"
.\.venv\Scripts\python.exe scripts\run_island_autonomous_loop.py `
  --output-dir runs\autonomous_v1 `
  --max-cycles 3 --macro-r1 1000 --macro-r2 500 `
  --execution-r1 50 --execution-r2 50 `
  --seeds 2 --start-seed 70700 `
  --opponents pass random --workers 8 --review-llm
```

The API key is used only for the final bounded Review Agent. The LLM cannot
write code, skip a round, promote a surrogate-only result, or disable the
120k stop gate. A later cycle uses real labels from the previous cycle; it
does not copy arbitrary external code or action tables.

## Phase-controller strategy language

The V2 genome now has a state-gated phase controller with seven optional
genes. A zero value preserves historical-label compatibility; a positive value
activates the corresponding control in the compiled route.

| Gene | Real action-level effect |
| --- | --- |
| `cash_to_hire_threshold` | raises the cash floor before daily hiring |
| `cash_to_land_threshold` | raises the cash floor retained after land purchase |
| `livestock_expansion_condition` | raises the cash floor retained after animal purchases |
| `market_hold_condition` | raises selling price thresholds before liquidation |
| `town_demand_switch_threshold` | enables profit-ranked crop purchasing when Town demand crosses the threshold |
| `endgame_horizon` | starts recovery/liquidation this many days before day 30 |
| `workload_per_hand_limit` | enables workload-based hiring with this capacity assumption |

The controller transitions monotonically:

```text
bootstrap -> capital setup -> compound production -> recovery/liquidation
```

It can delay capital setup until the configured opening day and reserve are
both satisfied, but it never falls back to bootstrap after a capital phase has
already been committed. Macro labels record
`strategy_compiler_version=compiler_v2_phase_controller`; they must not be
aggregated with legacy direct-policy labels.

## Mandatory LLM handoff after three completed cycles

After a three-cycle phase-controller run, use
`scripts/run_phase_controller_llm_handoff.py`.  It checks three hard gates
before any external model receives a report:

1. all requested cycles and all four rounds are completed;
2. declared episode counts match label rows and both round-level and row-level
   `agent_error_turns` are zero;
3. every macro label belongs to `compiler_v2_phase_controller` and both macro
   and execution surrogate artifacts exist.

It never substitutes the offline deterministic review for this handoff. Copy
`.env.example` to the ignored `.env` file and set the three
`RESEARCH_LLM_*` values. The handoff process can wait for both the experiment
and `.env`; once all gates and configuration are present it immediately writes
the bounded LLM review to `llm_handoff.json` in the experiment directory.
