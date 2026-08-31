# Fully Autonomous Two-Loop Optimization Agent

## 1. Purpose

The research system should autonomously improve a Kaggriculture policy while
keeping the two causal layers separate:

```text
G = macro-policy genome
    crops, livestock, land, hiring, capital timing, selling, liquidation

E = execution genome / execution plugin
    task generation, matching, reservations, routing, transport, action chains
```

The target is the long-horizon objective:

```text
J(G, E, z) = terminal own score, stability, and later competitive score
```

where `z` is a versioned context: environment version, seed, opponent, seat,
Town, market and public early-game observations.

The research agent is separate from the lightweight competition submission
agent. It may run EA, surrogates, LLM research and many offline rollouts; the
submission agent may only receive promoted, independently validated policies.

## 2. Autonomous roles

| Role | Responsibility | May do automatically | May not do automatically |
|---|---|---|---|
| Search Agent | Search papers, repositories, frozen-agent surfaces and local experiment history | Produce source records and queries | Copy external action tables/source code |
| Change Agent | Translate evidence into versioned genome/plugin interventions | Change existing `G` or `E` fields, create bounded probe manifests | Introduce unknown code mechanisms directly into the submission agent |
| Macro Search Agent | Search `G` under fixed `E` | EA population generation, surrogate screening, real rollouts | Reuse labels from another executor schema as compatible data |
| Execution Search Agent | Search `E` under fixed representative `G` | Execution genome/profile generation, trace collection, surrogate screening | Change macro genome during an execution panel |
| Review Agent (LLM) | Read four round reports and explain the evidence | Select next research priority; propose next high-level hypothesis | Promote a policy or override numerical gates |
| Orchestrator | Enforce order, budgets, data versions, stop gates and state writes | Start bounded jobs and chain valid artifacts | Run unbounded search or continue past a stop gate |

## 3. One outer research cycle

Each outer cycle contains exactly two macro rounds and two execution rounds.
The review is mandatory after all four reports; it is not an optional chat.

```text
              previous review + state + source memory
                                |
                                v
                    Search Agent + Change Agent
                                |
                bounded versioned change manifest
                                |
                                v
       ┌──────────────── Macro loop (E fixed) ────────────────┐
       │ Macro R1: broad EA population + real labels           │
       │ Macro surrogate: regression + classification + ranker │
       │ Macro R2: surrogate-selected exploit/explore samples  │
       └──────────────────────────────────────────────────────┘
                                |
             robust / ceiling / diverse / failure macro policies
                                |
                                v
     ┌────────────── Execution loop (representative G fixed) ─┐
     │ Exec R1: broad E profiles + matched traces              │
     │ Execution surrogate: score residual + trace metrics     │
     │ Exec R2: surrogate-selected E candidates                │
     └───────────────────────────────────────────────────────┘
                                |
                                v
                 Review Agent + deterministic gate judge
                                |
             next macro plan / next execution hypothesis / stop
                                |
                                └────────── next outer cycle
```

The two loops are deliberately **blocked**, not interleaved:

```text
Macro R1 -> Macro R2 while E_t is fixed
Execution R1 -> Execution R2 while G representatives are fixed
```

Otherwise a score change cannot be attributed to the macro policy or executor.

## 4. Macro loop: two surrogate-guided rounds

### Macro R1 — diverse factual data

Inputs:

```text
fixed executor E_t
current high-level plan from Review Agent
Change Agent macro bounds / ETO priors
macro archive and negative-transfer memory
```

Population composition should contain all of the following, not only good
candidates:

| Source | Typical share | Purpose |
|---|---:|---|
| local mutation of robust policies | 35% | exploit known good regions |
| crossover/recombination of diverse good policies | 20% | combine compatible mechanisms |
| ETO source-informed candidates | 15% | test transferred mechanisms |
| uncertainty / diversity candidates | 15% | reduce surrogate blind spots |
| deliberately weak / infeasible-edge controls | 15% | learn failure modes and constraints |

Run all candidates on a fixed multi-seed own-score panel. Store full
trajectory/asset records and domain keys. Train a **macro surrogate ensemble**:

```text
S_macro_reg(G, E_t)       predicted own score
S_macro_class(G, E_t)     probability of clearing a viability threshold
S_macro_rank(G, E_t)      pairwise ordering within matched seeds
U_macro(G, E_t)           ensemble uncertainty
```

### Macro R2 — evidence-guided candidates

Generate a smaller second population from:

```text
high predicted score
high uncertainty with plausible viability
mechanism-specific local ablations
diversity-preserving candidates
```

Evaluate it in the real environment on a held-out seed panel. Select four
representatives for the execution loop:

```text
robust leader
high-ceiling leader
structurally diverse leader
failure / stress control
```

No macro policy is promoted only because a surrogate predicts it well.

## 5. Execution loop: two surrogate-guided rounds

The macro representatives are frozen for this block. The execution search
space includes only versioned E genes and registered execution plugins.

```text
deadline weight
travel cost weight
task-switch penalty
persistent-task bonus
transport threshold
reservation strength
day-end feasibility margin
chain commitment duration
```

### Execution R1 — broad matched panel

For every fixed representative macro policy, evaluate a diverse E population
on identical `(seed, opponent, seat)` tuples. Collect both final reward and
action-neutral factual traces:

```text
productive confirmed work
late PASS root causes
task generation and assignment counts
deadline misses
travel / route completion
inventory and transport state
market / recovery outcomes
```

Train an execution surrogate, separately from the macro surrogate:

```text
S_exec_score(E | G, z)
S_exec_trace(E | G, z)
S_exec_rank(E | G, z)
U_exec(E | G, z)
```

### Execution R2 — targeted repair panel

Use the execution ensemble to choose candidates that either improve predicted
score or explain a trace bottleneck. Evaluate the selected candidates on new,
matched held-out seeds. The next executor is chosen only when it improves
score without a severe lower-tail collapse and without Agent errors.

## 6. Review Agent contract

After all four rounds, the Review Agent receives only structured artifacts:

```text
macro R1/R2 reports and surrogate diagnostics
execution R1/R2 reports and trace diagnostics
current G/E versions
negative-transfer memory
source provenance and Change Agent manifest
120k stop status
```

It must emit one JSON review with:

```text
primary bottleneck: macro / execution / interaction / insufficient evidence
evidence summary: numerical claims tied to report paths
next high-level strategy hypothesis
next search-space changes (existing genes only)
required controls and held-out validation panel
known negative-transfer risks
continue / pause recommendation
```

The Review Agent can choose the next question and high-level plan. It cannot
claim a mechanism is true without the deterministic gate judge accepting the
reported numerical evidence.

## 7. Change Agent contract

The Change Agent converts Search/Review output into one of three outcomes:

| Outcome | Meaning | What happens next |
|---|---|---|
| bounded gene change | Existing G/E fields are sufficient | Generate probe/EA bounds automatically |
| registered plugin change | Existing plugin interface can express it | Generate plugin configuration plus contract test |
| new mechanism | Requires new task/action/observation semantics | Create code-review proposal; do not auto-promote |

Every applied change must have:

```text
change_id
target layer
baseline version
affected genes / plugin
parameter bounds
expected trace or score change
failure condition
control panel
```

## 8. State, datasets and surrogate isolation

Every rollout label stores a domain key:

```text
policy schema
compiler version
macro genome version
executor schema/profile
environment version
objective
seed
opponent
seat
Town / market context availability
code and dataset hash
```

The system must never train one surrogate by silently mixing incompatible
domains. Compatible historical records can be used as ETO priors or features;
they are not treated as identical labels after G/E semantics change.

## 9. Gates and automatic exits

| Gate | Trigger | Action |
|---|---|---|
| contract gate | invalid action or Agent errors | reject candidate; do not train on its labels |
| coverage gate | incomplete seeds/controls | rerun/resume only missing shards |
| surrogate gate | poor held-out calibration/ranking | increase diversity or collect factual labels; do not trust prescreen |
| promotion gate | weak mean, lower-tail collapse, or low paired-win fraction | retain baseline; record negative transfer |
| code-change gate | unknown G/E field or new plugin | require generated tests and code review |
| 120k discovery gate | any zero-error rollout `own_score >= 120000` | pause all cycles, persist alert, and notify user |
| human-review gate | 120k candidate found | require held-out multi-seed validation before resume |
| budget gate | max cycles / episodes / wall time reached | stop cleanly and write resumable state |

The 120k threshold is a discovery alert, not proof of a stable strategy.

## 10. Fully automatic orchestration policy

The future command has this behavior:

```text
run N outer cycles, each with Macro×2 + Execution×2
after each report, scan the 120k stop gate
after four rounds, call Review Agent
persist all artifacts and state
begin the next cycle only if the review and numerical gates permit it
```

Suggested safe defaults:

```text
max outer cycles: 2
macro R1 / R2: small and medium bounded populations
execution R1 / R2: fixed four macro representatives
seeds per preliminary panel: 3
held-out seeds per promotion panel: 4
all jobs resumable by shard
```

The orchestrator must stop cleanly on API failure, missing artifacts, poor
surrogate evidence, candidate errors, the 120k gate, or budget exhaustion.
It must never silently continue with guessed data.

## 11. Implementation status on 2026-08-31

| Component | Status |
|---|---|
| versioned V5 macro genome and E genome | implemented |
| frozen opponent pool and matched execution evaluator | implemented |
| Source Scout / Change extraction / Review-direction primitives | partially implemented; Review Agent needs integration |
| mechanism probe generation | implemented |
| bounded macro/execution probe executor | implemented |
| 120k stop gate and periodic report monitor | implemented |
| Macro R1/R2 EA + macro ensemble controller | implemented in `scripts/run_v2_two_loop_experiment.py` |
| Execution R1/R2 EA + execution ensemble controller | implemented in `scripts/run_v2_two_loop_experiment.py` |
| control-plane four-round orchestrator and checkpoint/resume | implemented in `farm_agent/dual_loop_orchestrator.py` |
| checkpointed CLI and structured Review Agent handoff | implemented in `scripts/run_two_loop_cycle.py` |
| concrete Macro/Execution four-round runner adapters | implemented and smoke-validated |
| automatic LLM Review enablement when provider variables are configured | implemented in `scripts/start_two_loop_cycle.ps1` |

## 12. Concrete delivery order

The architecture is intentionally built in this order. The first milestone is
not an unconstrained autonomous coding bot; it is a reproducible experimental
machine.

```text
M1  Define `CycleManifest` and `CycleState` schemas.                    [done]
M2  Consolidate Macro R1/R2 generation, label ingestion and ensemble training. [done for V2]
M3  Consolidate Execution R1/R2 generation, traces and ensemble training. [done for V2]
M4  Implement `TwoLoopResearchOrchestrator` with checkpoint/resume.     [done]
M5  Connect Source/Change/Review agents through bounded manifests. [next; Review is connected, Source/Change remain next]
M6  Add promotion reports, 120k alert hand-off and an operator dashboard.
```

For M1--M4, the system must work with deterministic local policies and
existing frozen opponents even when the LLM API is unavailable. LLM use is an
evidence-guided proposal layer, not a runtime dependency for the evaluator.

## 13. Proposed public interfaces

```python
class TwoLoopResearchOrchestrator:
    def run_cycle(self, state: CycleState, budget: CycleBudget) -> CycleResult: ...

class MacroLoop:
    def run_two_rounds(self, *, fixed_executor, manifest, archive) -> MacroResult: ...

class ExecutionLoop:
    def run_two_rounds(self, *, fixed_macro_representatives, manifest, archive) -> ExecutionResult: ...

class ReviewAgent:
    def review(self, *, macro: MacroResult, execution: ExecutionResult,
               evidence: EvidenceArchive) -> ReviewDecision: ...
```

`CycleState` is the sole mutable control-plane artifact. It records the
current frozen G/E versions, scheduled/finished shards, report paths, data
domains, review decisions, and stop reason. This makes every interrupted
overnight run resumable and auditable.

## 14. Important non-goals

This system will **not** claim that a surrogate makes a 30-day policy valuable
from a short rollout. Long-horizon policies get labels from full 720-step
episodes; the surrogate only prioritizes which expensive evaluations to run.

It will also not automatically merge arbitrary external code or change the
competition entry point. External evidence is converted into hypotheses,
versioned genes, or registered plugins; only candidates clearing tests and
held-out gates can be promoted.

The next implementation task is therefore singular: build
`TwoLoopResearchOrchestrator` around these existing components, rather than
adding more independent scripts.
