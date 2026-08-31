# Dual-Agent ETO Research Automation

This subsystem is an **offline research agent**. It is not imported by the
Kaggriculture submission agent and does not use network or LLM calls during a
match.

## Roles

1. `SourceScoutAgent` reads the current research state, failed transfers and
   next gate. An LLM creates a bounded query plan, and source backends retrieve
   paper abstracts or records from a local source bank.
2. `MechanismExtractorAgent` converts those records into falsifiable mechanism
   cards. A card must cite retrieved source IDs, identify the target layer,
   propose bounded parameter values, define controls and expected observations,
   and state explicit failure conditions.
3. `mechanism_transfer.compile_mechanism_experiments` acts as the ETO gate.
   Existing versioned genes with acceptable relevance/risk may enter bounded
   parameter ablations. Unknown genes or new execution logic go to code review.

```text
research state + failures + reports
                 |
                 v
        SourceScoutAgent
                 |
        sources.json + URLs
                 |
                 v
    MechanismExtractorAgent
                 |
        mechanisms.json
                 |
                 v
       ETO transfer gate
          /             \
parameter ablation   code review
          |               |
          v               v
macro/executor loop   plugin + smoke
          \             /
           revalidation
                 |
           LLM reflection
```

## Configuration

The client uses an OpenAI-compatible JSON chat endpoint and reads credentials
only from process environment variables:

```powershell
$env:RESEARCH_LLM_BASE_URL = "https://provider.example/v1"
$env:RESEARCH_LLM_API_KEY = "..."
$env:RESEARCH_LLM_MODEL = "model-name"
```

Never commit an API key or put one in a manifest. Kimi, DeepSeek or another
provider can be used if its endpoint supports the configured JSON chat format.

## Evidence-gated agenda

The normal command does **not** repeat a hand-written broad question.  It
selects the next `pending` topic from `research_agenda` in
`docs/RESEARCH_STATE.json`.  A successful LLM cycle changes that topic to
`awaiting_evidence`; another cycle is refused until target-domain experimental
evidence is recorded.  Dependent topics remain blocked, so an LLM cannot skip
from a proposal to a later research stage.

After evidence is recorded, `ResearchDirectorAgent` may use the LLM to propose
one genuinely new next question from the accumulated reports, negative
transfers, and agenda history.  This preserves open-ended research rather than
limiting the program to a hand-written list.  The agenda controller rejects a
proposal that is too similar to an existing topic, requires a target layer and
success criterion, and never lets the proposed question itself promote code or
a policy.

Run the next agenda topic:

```powershell
.\.venv\Scripts\python.exe scripts\run_dual_agent_eto_cycle.py `
  --state docs\RESEARCH_STATE.json
```

After running and reviewing the bounded probe experiment, record one factual
outcome to unlock the dependent topic:

```powershell
.\.venv\Scripts\python.exe scripts\run_dual_agent_eto_cycle.py `
  --state docs\RESEARCH_STATE.json `
  --record-topic-outcome execution_e7_pass_root_cause `
  --outcome-status rejected `
  --outcome-summary "Matched held-out seeds found no PASS repair with a positive score-difference gain."
```

Valid outcome states are `validated`, `rejected`, and `inconclusive`.
`rejected` topics are also written to negative-transfer memory.  A manual
`--research-question` remains available only for an explicitly requested
one-off investigation; it is not the normal automation path.

To have the LLM formulate the next question immediately after recording
evidence, add `--ask-research-director`:

```powershell
.\.venv\Scripts\python.exe scripts\run_dual_agent_eto_cycle.py `
  --state docs\RESEARCH_STATE.json `
  --record-topic-outcome execution_e7_pass_root_cause `
  --outcome-status inconclusive `
  --outcome-summary "E7 is stable but still increases avoidable PASS; task-level traces are required." `
  --ask-research-director
```

The next normal run researches the resulting LLM-directed topic.  It is still
subject to source retrieval, mechanism validation, bounded probes, and matched
Kaggriculture evidence.

Structured reports can also be ingested without manually writing an outcome.
For the E7 root-cause trace this both computes the verdict locally and stores
the report path in research state:

```powershell
.\.venv\Scripts\python.exe scripts\run_dual_agent_eto_cycle.py `
  --state docs\RESEARCH_STATE.json `
  --ingest-evidence-report reports\e7_pass_root_cause_all_frozen_57220.json `
  --topic-id execution_e7_pass_root_cause
```

Once a local report has been ingested, ask the director without retyping any
question or summary:

```powershell
.\.venv\Scripts\python.exe scripts\run_dual_agent_eto_cycle.py `
  --state docs\RESEARCH_STATE.json `
  --ask-research-director
```

Optional local records can be supplied with `--local-source-bank`. By default,
the source agent searches arXiv abstracts and GitHub repository metadata. A
`GITHUB_TOKEN` is optional but avoids the low anonymous API rate limit. Kaggle
notebooks/replays should be downloaded through the user's competition access
and indexed through the local source bank; this workflow does not bypass Kaggle
permissions. The run writes four immutable
files below `runs/research_agent/<timestamp>/`:

- `sources.json`
- `mechanisms.json`
- `experiment_manifest.json`
- `decision.json`
- `macro_probes.json` (when a completed V5 aggregate is supplied)
- `execution_probes.json` (when a completed V5 aggregate is supplied)

The probe files contain the incumbent control plus one-factor-at-a-time values
proposed by accepted cards. This is the first target-domain test, not a final
EA population. Macro probes can be passed to the existing V5 collector under a
fixed E2 executor; execution probes must be evaluated against fixed matched V5
policies.

`scripts/execute_mechanism_probes.py` is the standard bounded experiment
executor.  It evaluates macro probes with E2 fixed and execution probes with
the incumbent V5 macro policy fixed; every candidate receives the same seeds
as its matching control.  For an artifact directory printed by a completed
research cycle, run:

```powershell
.\.venv\Scripts\python.exe scripts\execute_mechanism_probes.py `
  --macro-probes runs\research_agent\<timestamp>\macro_probes.json `
  --execution-probes runs\research_agent\<timestamp>\execution_probes.json `
  --seeds 3 `
  --start-seed 58000 `
  --output reports\mechanism_probe_<timestamp>.json
```

The output has per-rollout `records` and matched `candidate_summaries`; it is
also discovered by the 120k candidate-stop scanner.  This runner is deliberately
bounded: it cannot silently turn an LLM suggestion into an unbounded EA run.

## Automation boundary

This cycle may automatically enqueue **bounded parameter experiments** over
existing V5 macro genes or versioned execution genes. It cannot:

- copy external source code or fixed action tables;
- edit the competition submission;
- introduce an unknown gene without code review;
- promote a mechanism before target-domain matched rollouts;
- bypass the macro, execution and revalidation gates.

The external source is a prior. Only Kaggriculture rollout evidence can promote
the mechanism into a later research round.

## Candidate-discovery stop gate

The research loop has an explicit human-review exit condition.  When any
structured report contains a zero-error rollout with `own_score >= 120000`,
the local stop gate writes the candidate's policy, executor, opponent, seed,
seat, score and report path into `research_control.stop_event` in
`docs/RESEARCH_STATE.json`, then pauses all later automatic research commands.
This is a **discovery alert**, not proof that the policy is stable.  Human
review should first request held-out multi-seed validation.  Resume only after
that review:

```powershell
.\.venv\Scripts\python.exe scripts\run_dual_agent_eto_cycle.py `
  --state docs\RESEARCH_STATE.json `
  --resume-research
```

For reports written by a collector outside the dual-agent command, scan the
whole report directory without manually naming a report:

```powershell
.\.venv\Scripts\python.exe scripts\check_candidate_stop.py `
  --state docs\RESEARCH_STATE.json `
  --reports-dir reports
```
