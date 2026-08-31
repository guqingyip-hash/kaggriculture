# Execution research protocol

## Purpose

Macro strategy and execution are separate search axes:

```text
PolicyGenome -> what economic route should be attempted
ExecutionGenome -> how existing workers realize that fixed route
Research gate -> which axis currently explains the loss
```

The current V3-to-V4 chain remains the fixed `E2_transport_chain` macro
baseline. Nothing in this protocol changes those running episodes.

## Domain identity

Every dataset and surrogate must bind all of:

```text
genome_schema
strategy_compiler_version
execution_schema
executor_profile
objective_version
environment_version
training_dataset_sha256
```

Changing an executor changes the data distribution. A macro surrogate trained
under E2 may be retained as `f_macro(policy)`, but it must not be presented as
a complete predictor for another executor. Later execution models learn the
matched residual:

```text
g_exec(policy, executor) = score(policy, executor) - score(policy, E2)
joint prediction = f_macro(policy) + g_exec(policy, executor)
```

## Versioned execution genome

`farm_agent/execution_genome.py` owns the `execution_v2` schema:

| Gene | Scheduler effect |
|---|---|
| `deadline_weight` | Multiplies deadline urgency |
| `travel_cost_weight` | Charges distance in global matching |
| `task_switch_penalty` | Penalizes abandoning a surviving assignment |
| `persistent_task_bonus` | Rewards continuing the same task |
| `transport_value_threshold` | Protects high-value carried inventory from field reassignment |
| `reservation_strength` | Enables target/resource reservation at `>= 0.5` |
| `day_end_feasibility_margin` | Requires spare hours before accepting a route |
| `chain_commitment_hours` | Temporarily locks a still-valid assigned task |

E2 keeps historical behavior. E4-E6 are experimental controls, not promoted
agents:

- E4: deadline-first;
- E5: value-gated chain;
- E6: reservation and workload scheduling.

## First matched experiment

After a valid V4 macro aggregate exists, build the panel without running it:

```powershell
.\.venv\Scripts\python.exe scripts\build_execution_matched_experiment.py `
  runs\datasets\<macro-aggregate>.json `
  --output runs\manifests\execution_matched_v1.json
```

Default budget:

```text
5 structural categories x 4 policies = 20 policies
20 policies x 4 executors x 8 identical seeds = 640 episodes
```

Categories are livestock-heavy, crop-intensive, labour-intensive,
land-expansion, and robust-low-variance. Selection is deterministic and does
not permit one policy to occupy multiple categories.

## Required labels

Terminal labels:

```text
mean_score, worst_seed_score, score_stddev, risk_adjusted_score, delta_vs_E2
```

Execution labels:

```text
effective_task_completion_rate
avoidable_pass_hours
travel_hours
deadline_misses
reservation_conflicts
stranded_inventory_value
action_chain_completion_rate
plan_realization_gap
```

The first implementation must distinguish observed facts from reconstructed
diagnostics. A reconstructed allocator result must not be logged as a fact.

The operational definitions and trace commands are in
`docs/TEMPORAL_ROUTE_AND_TRACE_PROTOCOL.md`.

## Promotion gate

For every policy and seed, compare E4-E6 against E2 on the same seed. Keep an
executor only when it:

1. has zero agent errors;
2. improves matched mean delta across more than one policy category;
3. does not materially damage worst-seed performance;
4. improves economic output, not merely non-PASS rate;
5. produces the trace change predicted by its registered proposal.

Do not run joint PolicyGenome x ExecutionGenome EA until the matched dataset
contains enough cross-policy evidence to separate macro value from execution
residuals.

## Negative-transfer memory

Rejected mechanisms remain recorded with their domain and failure condition.
For example, `always_finish_transport` must not be proposed again as a generic
improvement. A later proposal may revisit it only under a narrower observable
condition and with E2 plus the rejected mechanism as controls.
