# ETO, Execution Audit, and Action-Chain Preparation

## Status

This document records preparation work completed while the five-arm livestock
ETO rollout is running.  None of the components below is imported by the
submitted `main.py`.

## 1. ETO decision rule

`scripts/analyze_livestock_transfer_probe.py` treats a **genome**, not an
episode, as the statistical unit.  It reports each source arm's score and
margin relative to `target_only`, with a bootstrap interval over genome means.

Promotion gate after all 1,000 episodes finish:

1. every arm has 25 genomes and 200 matched episodes;
2. no agent error turns;
3. a source prior has positive held-out score-difference gain and its 95%
   bootstrap interval does not materially cross a large negative value;
4. the gain is not concentrated in only one opponent, seed, or seat.

Only passing priors may seed a later EA population.  A failing prior remains a
frozen opponent or negative-transfer example.

## 2. Static high-throughput route evidence

`scripts/profile_frozen_routes.py` reads immutable V16/V17 action tapes and
writes a day-level profile.  The initial static counts are:

| Route | Steps | Build pasture | Plant | Water | Harvest | Feed | Care | Buy land | Hire orders |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V16 premium market | 720 | 13 | 199 | 1,010 | 390 | 290 | 967 | 2 | 264 |
| V17 market storage | 719 | 14 | 187 | 947 | 394 | 321 | 318 | 2 | 277 |

Both buy animals and hire on step 0, first harvest around step 103–104, and
first land around step 148–160.  This is evidence of a continuous production
loop, not evidence that exact replay action tapes should be copied.

## 3. PASS audit

The legacy action-value trace retains its coarse historic metric
(`pass_avoidable` / `pass_unavoidable`).  `farm_agent.pass_audit` adds a
per-unit classification:

- `pass_reachable_work`: visible work can be reached and serviced before day end;
- `pass_work_not_reachable_today`: visible work exists but should not be charged
  as an immediate execution failure;
- `pass_transport_pending`: the unit carries inventory and needs a transport
  chain assessment;
- `pass_no_visible_work`: no observable service task exists.

`trace_action_value.py` now records these detail counts without changing any
policy action.  `scripts/audit_pass_opportunities.py` aggregates them.

## 4. Action-chain interface

`farm_agent.action_chains` provides declarative, task-level options:

- `feed_herd`;
- `service_animals`;
- `recover_crops`;
- `plant_and_grow`;
- `clear_capacity`.

Chains rank compatible persistent tasks.  They do not currently execute
primitive movements and are deliberately not wired into the promoted Agent.
The correct next experiment is a controlled ablation that compares a selected
chain scheduler against the existing global task queue on matched conditions.

## 4.5 Experimental plan commitment

`farm_agent.plan_contract` now compiles the selected policy into an observable
daily task budget and provides a `PlanCommitment` with a holding period and a
minimum switch-improvement gate.  The production optimizer keeps this feature
off by default.  `experiment_agents/committed_optimizer.py` is the explicit
ablation candidate with a three-day commitment and a 500-point switching gate.

The commitment experiment must be evaluated against the unchanged daily
selector on the same seeds, opponents and seats.  It is not a claim that
longer commitment is always good: an emergency exit rule will be needed before
promotion if market or execution evidence shows a route has become infeasible.

## 5. Next decision

When the ETO data is complete, first run the analyzer.  Then choose among:

1. target-only EA initialization if all source priors fail;
2. a mixed initialization with only verified source priors;
3. an action-chain ablation before more high-level strategy search if the PASS
   audit shows reachable work is still being left undone.
