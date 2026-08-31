# Unified PolicyGenome and Surrogate Search Pipeline

## Status

The pipeline is experimental and does not alter `main.py`. Its fixed feature
schema is `farm_agent.unified_genome.UnifiedPolicyGenome`.

```text
UnifiedPolicyGenome
  -> repair_unified_genome
  -> unified_policy / FarmPolicy
  -> planner, task queue, action executor, validator
  -> real Kaggriculture rollout labels
  -> regression + win classification + pairwise ranking surrogates
  -> large-population prescreen
  -> real held-out validation
  -> append labels and retrain
```

## Gene coverage

The schema includes five crop targets and timing, geese/cows/sheep, purchase
and feed controls, hiring, land expansion, selling and liquidation, fertilizer
gates and target crops, plus all currently supported executor switches. A
disabled crop or animal is represented by target count `0`; fertilizer uses an
explicit gate. Every retained field maps to a current `FarmPolicy` or
`ExecutionOptions` field.

## Reproducible commands

Generate a candidate population:

```powershell
.\.venv\Scripts\python.exe scripts\generate_unified_population.py `
  --size 1000 --seed 39000 `
  --output runs\unified_pipeline\population_39000.json
```

Collect true labels. This evaluates every genome against every listed opponent,
seed, and both seats; it is resumable.

```powershell
.\.venv\Scripts\python.exe scripts\collect_unified_rollouts.py `
  runs\unified_pipeline\population_39000.json `
  --opponents modern_global_v5 modern_town_demand frozen_notebook_v16_premium_market frozen_notebook_v17_market_storage `
  --seeds 3 --start-seed 39000 `
  --output runs\unified_pipeline\labels_39000.jsonl --resume
```

Train the three surrogate artifacts:

```powershell
.\.venv\Scripts\python.exe scripts\train_unified_surrogates.py `
  runs\unified_pipeline\labels_39000.jsonl `
  --output runs\unified_pipeline\surrogates_39000.json
```

Prescreen a fresh large population, then send only its Top-K to the real
collector under unseen seeds and opponents:

```powershell
.\.venv\Scripts\python.exe scripts\prescreen_unified_population.py `
  runs\unified_pipeline\population_39000.json `
  runs\unified_pipeline\surrogates_39000.json `
  --top-k 50 --output runs\unified_pipeline\top50_39000.json
```

## Gate before trusting a surrogate

Do not use the model to make promotion decisions until labels contain both
wins and losses, multiple seeds, both seats, and at least four materially
different opponents. The six-game smoke has only losses, so its classifier is
correctly uninformative and exists solely to validate the pipeline.

## Promotion rule

Only a candidate that beats the current production baseline on held-out seeds
and opponents, with no agent errors and no unacceptable lower-tail regression,
may become a submission experiment. The main entry point remains unchanged
until that gate is passed.
