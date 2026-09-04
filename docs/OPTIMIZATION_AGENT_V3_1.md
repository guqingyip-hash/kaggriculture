# Optimization Agent V3.1: unattended research loop

## Purpose

The loop searches one high-level policy layer and one execution layer with
real Kaggriculture rollouts.  It is an offline research system: it does not
import or overwrite the competition `main.py`, and it never submits to Kaggle.

## One outer cycle

```text
immutable M0 + immutable E0
        |
        +-- Macro or Phase EA block (M0 -> M1; E0 fixed)
        +-- Execution EA block (E0 -> E1; M1 fixed)
        +-- real 2 x 2 audit: M0E0, M1E0, M0E1, M1E1
        +-- 40-seed held-out audit only when M1E1 wins the first audit
        +-- constrained LLM review chooses exactly one next layer
        `-- next checkpointed outer cycle
```

`macro` changes only economics/assets/selling genes; `phase` changes only the
seven phase-control genes.  The execution block changes only `ExecutionGenomeV3`.
The runner writes an immutable manifest before every block, so fixed macro and
execution artifacts are recorded rather than inferred later.

## Gates

- Any agent error, missing label, runner exception, invalid LLM response, or
  missing LLM configuration produces `status: paused`; no later stage is
  bypassed.
- Surrogate models are trained only from their own labelled domain.  They
  prefilter proposals after sufficient labels exist; they never promote a
  strategy and cannot trigger success alone.
- A candidate is only promoted after it wins the matching 40-seed held-out
  audit.
- The loop stops only for a real, zero-error M1E1 held-out result with both
  mean and P10 score at least 120,000, or at the configured research-period
  cap.  The former creates `120k_alert.json`.

## Recovery and monitoring

`loop_state.json` checkpoints the exact stage and artifacts.  Collectors use
their existing `--resume` episode de-duplication, so a restart only fills
unfinished work.  Use:

```powershell
.\scripts\start_optimization_agent_loop.ps1
.\scripts\resume_optimization_agent_loop.ps1
```

Read `status.json` for the current stage, pause reason, and incumbent artifact
paths.  Power loss stops computation but does not invalidate completed JSONL
labels or checkpoints.
