# Architecture audit and refactor — 2026-08-28

## Scope

The promoted entry remains unchanged: `main.py` still calls the default
`optimization_agent(obs)`. No experimental policy was promoted.

## What was retained

The many short files under `experiment_agents/` are reproducible experiment
entry points, not disposable production duplication. Each binds a specific
hypothesis to a reportable evaluator target. They remain outside `main.py`.

## What was refactored

### Execution configuration

Five independent execution booleans were forwarded through
`optimization -> controller -> planning`. They are now one immutable
`ExecutionOptions` value with named profiles:

- `DEFAULT_EXECUTION`
- `DEADLINE_ONLY_EXECUTION`
- `DEADLINE_RESERVATION_EXECUTION`
- `TRANSPORT_ONLY_EXECUTION`
- historical `EXECUTION_V2`
- `VALUE_GATED_CHAIN_EXECUTION`

`OptimizationConfig` now holds selector controls plus exactly one execution
profile. This prevents accidental flag mixtures and makes each experiment's
configuration visible in its wrapper.

### Module coupling

`action_chains` formerly imported concrete `Task`, while `tasks` needed chain
multipliers. It now uses a small structural task protocol and task-kind strings;
`tasks` depends one-way on `action_chains`.

### Matched ablation runners

The value-gated runner previously mutated the commitment runner's module-global
`VARIANTS`. Shared protocol code now lives in `scripts/matched_ablation.py`;
each named runner only declares its own mapping.

## Remaining design debt

| Area | Decision |
|---|---|
| Analytical candidate score | Candidate generator only; never treat it as a rollout ground truth for EA. |
| Global tasks plus fallback planner | Keep stable until a reachable-PASS root-cause trace exists. |
| V2/V3 historical aliases | Preserve as report aliases; do not use as new candidates. |
| Large document set | Preserve evidence; add an index when active gates settle. |
| Frozen notebook sources | Keep isolated; do not merge into production before provenance and target-version validation. |

## Dependency shape

```text
models -> board / routing / action_chains -> tasks / planning / economics -> controller
state + memory + validation are environment boundaries
strategy -> optimization (OptimizationConfig) -> main
experiment_agents + scripts stay outside the production dependency graph
```

## Verification

- Python compilation completed for `farm_agent`, `experiment_agents`, `scripts`, and `tests`.
- 53 focused contracts passed during the refactor.
- 233/233 test modules passed when excluding `test_data_infrastructure`.
- The excluded module has four `TemporaryDirectory` write/cleanup errors because this Codex sandbox denies the Windows temp directory; no agent assertion failed.
- Two-seat local smoke against `pass`: zero agent errors, mean score 34,687.
- Isolated submission build passed: `reports/refactor_submission_33300.zip`.
- SHA256: `95432ef9580812f3efeb88491ee519dd864a9683050f3cf2361b0df0109fdffd`.

## Next gate

Do not add execution flags. Represent any executor behavior as one named
`ExecutionOptions` profile, test it in an experimental entry point, and judge
it with a matched report. The next substantive task is reachable-PASS root
cause diagnosis, not multiplier tuning or broad EA search.
