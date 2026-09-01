# Kaggriculture Optimization Agent: Architecture Report

**Date:** 2026-09-01  
**Scope:** local research system, not the Kaggle submission entry point.

## Executive summary

The project now has a resumable local Optimization Agent loop that connects real Kaggriculture rollout, audit gates, surrogate-assisted candidate selection, bounded LLM experiment design, and causal layer isolation.

It repeatedly answers one constrained question:

```text
Which bounded change should be tested next, while all other causal layers remain fixed?
```

The live service runs under `runs/optimization_agent_live_20260901/`. It cannot automatically modify the Kaggle submission agent, Git history, Python source code, or environment configuration.

## System flow

```text
real R1 rollout -> completeness/error audit -> surrogate ranking -> real R2 rollout
      -> candidate beats incumbent? -> conditional held-out -> LLM review
      -> one bounded next-layer request -> immutable next manifest
```

## Causal layers

| Layer | Search variables | Frozen variables | Evaluation contract |
|---|---|---|---|
| Macro | crops, livestock, land, hiring, cash reserve, selling and fertilizer genes | phase-control and execution genes | island R1 -> surrogate R2 -> held-out only after beating incumbent |
| Phase | the seven phase-controller genes | all macro and execution genes | phase-only R1 -> surrogate R2 -> held-out only after beating incumbent |
| Execution | executor profile, transport day, productive hours, persistence bonus | exact macro and phase genome | paired baseline/candidate on identical seeds |
| Search space | future allowed macro/phase gene groups and bounded budgets | current policy | routes to macro or phase; cannot change a policy directly |

`farm_agent/island_ea.py` declares and enforces these partitions. Macro construction restores all phase/execution fields from the audited incumbent; phase construction restores macro/execution fields; the execution manifest rejects any candidate differing outside execution fields.

## Main components

| Component | File | Responsibility |
|---|---|---|
| Persistent outer state | `farm_agent/optimization_agent_loop.py` | stage, pending patch, evidence, events and stop reason |
| Dispatcher | `scripts/run_optimization_agent_loop.py` | routes LLM request, invokes experiments, audits and checkpoints |
| Island EA | `farm_agent/island_ea.py` | isolated four-island macro/phase populations |
| Macro R2 | `scripts/evolve_macro_control_population.py` | macro-only surrogate prefilter |
| Phase R2 | `scripts/evolve_phase_control_population.py` | phase-only surrogate prefilter |
| Execution pairing | `scripts/build_execution_patch_experiment.py` | immutable matched baseline/candidate jobs |
| Execution audit | `scripts/aggregate_execution_patch.py` | paired deltas and completeness checks |
| Held-out builder | `scripts/build_heldout_population.py` | turns only an R2 incumbent-beater into fresh validation |
| Inner rounds | `scripts/run_v2_two_loop_experiment.py` | resumable R1/R2 rollout and surrogate calls |
| Start/recover | `scripts/start_optimization_agent_loop.ps1`, `scripts/resume_optimization_agent_loop.ps1` | initial launch and interrupted-run recovery |

## State machine and recovery

```text
select_change -> build_cycle -> run_cycle -> audit_cycle -> review_cycle
                                           |                 |
                                           +-----------------+

paused  = invalid LLM output, incomplete labels, Agent errors, schema mismatch,
          runner failure, or held-out failure
stopped = only a complete real zero-error rollout reaches >= 120,000
```

Each rollout has a deterministic episode ID. Collectors with `--resume` skip recorded IDs, so shutdown does not repeat completed work or corrupt the label bank.

## LLM boundary

The LLM is an experiment designer, not a code editor. It may request exactly one layer per cycle:

```text
macro | phase | execution | search_space
```

Several numeric changes are allowed within the chosen layer, but only within whitelist and local step limits in `farm_agent/llm_genome_patch.py`. It cannot edit source code, submission files, Git, arbitrary files, or environment settings. Invalid output causes a safe pause.

The LLM connection reads these `.env` fields and never writes their values into reports or Git:

```text
RESEARCH_LLM_BASE_URL
RESEARCH_LLM_API_KEY
RESEARCH_LLM_MODEL
```

## Evidence and promotion policy

1. A surrogate ranks candidates; it never proves a result.
2. Any non-zero `agent_error_turns` invalidates the labels.
3. Macro/phase R2 must beat the audited incumbent before a fresh 40-seed held-out task is created.
4. Execution candidates must first beat their exact paired baseline before 40-seed paired validation.
5. Only a complete real zero-error rollout score >=120,000 stops the service. A surrogate prediction cannot stop it.

## Parallelism

Macro, phase and held-out rollout use **8 workers by default**. On this machine, a 128-episode smoke completed with 128 complete labels, zero Agent errors, no duplicate episode IDs, and normal worker exit. The hardware has 16 physical cores / 32 logical threads.

The current execution-patch collector remains serial intentionally: it uses a single recoverable JSONL writer to preserve exact paired evidence. Parallel execution collection is an explicit future optimization, not a correctness shortcut.

## Current operational status

At report creation the live service is executing the first `phase_control` Macro R1 round. The service started and checkpointed successfully, but this is not evidence that the full research loop has produced a strong strategy.

Read live evidence from:

- `runs/optimization_agent_live_20260901/status.json`
- `runs/optimization_agent_live_20260901/loop_state.json`
- `runs/optimization_agent_live_20260901/cycle_0000_phase_control/cycle_state.json`

## Verified versus still to verify

| Item | Status |
|---|---|
| State checkpoint and resume semantics | verified by unit tests and smoke |
| Phase-only route through R1/R2 | smoke-tested |
| Macro-only isolation | component-tested; live R1 is running |
| Execution paired control | real smoke-tested; rejected-patch recovery tested |
| 8-worker collector | real 128-episode smoke-tested |
| Automatic macro/phase held-out promotion | implemented; awaiting a qualifying live candidate |
| Repeated LLM cycles | implemented and started; awaiting first completed live cycle |
| 120k stop gate | implemented; no qualifying real result exists yet |

## Practical interpretation

This is an Optimization Agent operationally: it creates a bounded experiment, evaluates it in a real environment, learns from labels, asks an LLM for the next permitted causal question, and maintains a reproducible audit trail. It is not yet a proven high-performing Kaggriculture agent. The remaining question is empirical: whether this isolated optimization process discovers strategies substantially above the current score range.
