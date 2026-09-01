# Unattended Optimization Agent Loop

## Purpose

This service searches one causal layer at a time.  It is not allowed to
overwrite the Kaggle submission agent, edit Python source from an LLM response,
or promote a surrogate prediction as if it were a real game result.

```text
real R1 rollout -> audit -> surrogate ranking -> real R2 rollout
    -> conditional held-out -> LLM bounded request -> next isolated layer
```

The durable controller is
`scripts/run_optimization_agent_loop.py`.  Its checkpoint is
`loop_state.json`; `status.json` is a human-readable current-status mirror.
The default macro/phase rollout budget uses eight workers.  A 128-episode
local smoke on the target machine completed with unique episode IDs and zero
Agent errors.  The paired execution collector remains serial by design until
its JSONL writer is upgraded to a safe parallel merge.

## The four isolated experiment layers

| Layer | May vary | Must remain frozen | Real evaluation |
|---|---|---|---|
| `macro` | crops, livestock, land, hiring, selling, fertilizer and capital timing genes | seven phase genes and four execution genes | Island EA R1 -> surrogate R2 -> conditional held-out |
| `phase` | the seven phase-controller genes | all macro genes and execution genes | Phase-only island R1 -> surrogate R2 -> conditional held-out |
| `execution` | executor profile plus transport, productive-hour and persistence parameters | all macro and phase genes | paired baseline/candidate runs on identical seeds |
| `search_space` | future allowed macro or phase gene group and bounded per-round budget | current policy itself | routes to `macro` or `phase`; it never changes a policy directly |

`farm_agent/island_ea.py` declares these field partitions.  A test fails if a
macro population drifts in phase/execution fields.  The execution manifest
builder rejects any proposed candidate that differs from its baseline outside
the execution-field list.

## State machine and recovery

```text
select_change -> build_cycle -> run_cycle -> audit_cycle -> review_cycle
       ^                                                      |
       +------------------------------------------------------+

paused: malformed LLM response, incomplete labels, Agent errors,
        schema/domain mismatch, runner failure, or held-out failure
stopped: only a complete, real, zero-error rollout reaches >= 120,000
```

Every collector writes episode IDs and supports `--resume`.  After power loss,
`resume_optimization_agent_loop.ps1` reads the same `loop_state.json`; already
recorded episode IDs are skipped.  A resumed run never treats a partial JSONL
as a completed experiment.

## Gates

1. **R1:** real rollout labels must be complete and contain zero agent-error
   turns.  Surrogates are trained only from labels in that domain.
2. **R2:** the surrogate may rank a candidate pool but cannot itself promote
   any candidate.
3. **Held-out:** a macro/phase candidate must exceed the audited incumbent's
   R2 mean before it receives a fresh 40-seed real rollout.  An execution
   patch must first beat its paired baseline; it then receives a 40-seed paired
   run.
4. **Stop:** a prediction never stops the service.  Only a complete real label
   with `agent_error_turns == 0` and score at least 120,000 produces the stop
   gate and the reproducible evidence package.

## LLM boundary

The LLM is an experiment designer, not a code editor.  It reads the previous
real evidence and emits one request only: `macro`, `phase`, `execution`, or
`search_space`.  Within the selected layer it may modify several numeric
fields, but only inside the whitelist and one-step bounds enforced by
`farm_agent/llm_genome_patch.py`.  Any other field, source-code proposal, or
invalid JSON pauses the loop rather than being interpreted creatively.

The controller reads `RESEARCH_LLM_BASE_URL`, `RESEARCH_LLM_API_KEY`, and
`RESEARCH_LLM_MODEL` from the repository `.env`.  They remain outside Git.

## Before launching a long run

Run the end-to-end smoke suite once with each route:

1. phase route (already smoke-tested);
2. macro route, including macro-only R2 evolution;
3. execution route, including a deliberately positive/negative paired patch;
4. one conditional held-out promotion;
5. interrupt R1 and R2, then resume and verify episode de-duplication.

Only after these five checks pass should the unlimited PowerShell launcher be
used.  Until then, the system is a tested control-plane plus component-level
smokes, not a fully certified unattended research service.
