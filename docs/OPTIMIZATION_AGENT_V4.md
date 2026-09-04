# Optimization Agent V4

## Purpose

V4 searches an expressive behaviour basis rather than copying frozen action
tapes. A candidate is the product of two independently versioned programs:

```text
MacroGenomeV4 (route and economic intent)
×
ExecutionGenomeV4 (stateful chains and scheduling)
```

V3 labels are immutable historical evidence. They may seed V4 candidates, but
they are never silently mixed into a V4 surrogate.

## Macro representation

Every genome has four route slots. Each route has exactly five stages:
bootstrap, capacity setup, livestock setup, compound growth and liquidation.
The first base-economy search activates one route only. Optional routes and the
public-state gate remain represented but disabled until the base economy passes
the 40-seed stability Gate.

Each stage carries bounded public-state predicates, a minimum commitment,
cash/land/labour budgets, crop and herd targets, storage rules and transport
triggers. The compiler is monotone: ordinary observations cannot move a route
backward, and liquidation cannot reopen investment.

## Execution representation

The V4 executor keeps the tested global task queue but gives every task
semantic chain metadata. Persistent chain instances retain a unit across task
ID changes, expire after bounded reservation/stall time and fall back according
to the execution genome. Searchable controls include chain/task weights, worker
role ratios, batching, transport thresholds, interruption margin and failure
policy.

The seven chain families are crop, livestock setup, livestock daily service,
fertilizer, capacity recovery, market recovery and liquidation.

## Evidence pipeline

Every real label records exact schema/compiler/environment versions, source
island, mechanism source, seed, seat, terminal score and daily decision-time
snapshots with 1/3/7/15-day and terminal return labels.

Four islands preserve distinct proposal sources:

- A: V3 migrations and local variation;
- B: transparent frozen-agent mechanism priors;
- C: cross-mechanism recombination;
- D: broad random exploration.

The surrogate is disabled until 500 valid V4 labels exist. It then provides
regression, above-median classification, pairwise ranking and bootstrap
uncertainty. Real rollout remains the only promotion evidence.

## Commands

Generate and run the seven representability probes:

```powershell
.\.venv\Scripts\python.exe scripts\generate_v4_mechanism_probes.py `
  --output runs\optimization_agent_v4\representability\population.json

.\.venv\Scripts\python.exe scripts\collect_v4_rollouts.py `
  runs\optimization_agent_v4\representability\population.json `
  --opponents pass --seeds 1 --seats 0 --workers 8 `
  --output runs\optimization_agent_v4\representability\labels.jsonl --resume

.\.venv\Scripts\python.exe scripts\audit_v4_representability.py `
  --runtime-labels runs\optimization_agent_v4\representability\labels.jsonl `
  --output reports\v4_representability.json
```

Run the 20-candidate smoke:

```powershell
.\.venv\Scripts\python.exe scripts\collect_v4_rollouts.py `
  runs\optimization_agent_v4\smoke\population.json `
  --opponents pass --seeds 1 --seats 0 --workers 8 `
  --output runs\optimization_agent_v4\smoke\labels.jsonl --resume
```

Start or resume the four-island search:

```powershell
.\.venv\Scripts\python.exe scripts\run_v4_island_search.py `
  --output-dir runs\optimization_agent_v4\island_search `
  --generations 20 --population-size 64 --seeds 2 --workers 8 `
  --v3-macro-panels runs\optimization_agent_v3_1\outer_030\macro\cycle_004\macro_panels.json `
  --v3-execution runs\optimization_agent_v3_1\outer_030\execution\execution_incumbent.json `
  --resume
```

The search checkpoints after every generation and every rollout label. A
candidate reaching robust screening fitness of 100k receives a fixed 40-seed
held-out test. The loop stops only when its held-out P10 reaches 120k with zero
Agent errors.

## Safety boundaries

- V4 never edits or imports the submission entry point.
- Old and new labels have incompatible schemas and cannot share a surrogate.
- Collector failures become explicit error labels and stop the Gate.
- Surrogate predictions never trigger promotion or the 120k stop condition.
- The first search uses the pass opponent and a single route; Town/opponent
  routing is enabled only after the base production system is strong.
