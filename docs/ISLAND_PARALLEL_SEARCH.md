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

