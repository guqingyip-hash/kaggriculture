# Kaggriculture Execution V2 - Luna Implementation Task

Last updated: 2026-08-27

## 0. Mission

Build an experimental Execution V2 that turns a fixed `FarmPolicy` into
legal, timely, non-duplicated, and economically useful hourly actions.

Execution V2 is not a new macro strategy. It must first prove that the same
high-level policy can be executed more reliably. Do not change the promoted
`main.py` entry point or the high-level EA genome in this task.

The objective is:

```text
maximize confirmed useful work
- invalid or no-effect actions
- avoidable travel
- expired-task loss
- terminal unharvested / undelivered value
```

## 1. Current architecture and non-negotiable boundaries

Read `docs/ARCHITECTURE.md`, `docs/MULTI_MODEL_HANDOFF.md`, and the current
working tree before editing. The worktree contains uncommitted changes from
other agents; preserve unrelated changes.

Current responsibilities:

| Module | Responsibility |
|---|---|
| `farm_agent/state.py` | Adapt the loose observation dictionary into `AgentState` |
| `farm_agent/tasks.py` | Persistent tasks, deadlines, task matching |
| `farm_agent/planning.py` | Unit planning, reservations, scheduling ledger |
| `farm_agent/routing.py` | Deterministic next movement action |
| `farm_agent/memory.py` | Per-episode and cross-hour memory |
| `farm_agent/controller.py` | Orchestration and validation boundary |
| `farm_agent/validation.py` | Final legal-action normalization only |
| `farm_agent/effect_audit.py` | Requested action versus observed effect |

Keep these boundaries. Do not move economic policy into the route planner or
move observation parsing into the scheduler.

The production path must remain behaviorally unchanged until the promotion
gate in Section 8 passes. Put the new behavior behind one of:

```text
an explicit FarmPolicy flag with a legacy default, or
an isolated experimental scheduler / experiment agent.
```

Do not silently replace the legacy scheduler.

## 2. Evidence that motivates this task

The existing action audit on 8 full episodes reported:

| Failure mode | Observed result |
|---|---:|
| WATER no-effect requests | about 86% |
| HARVEST no-effect requests | about 80% |
| PLANT no-effect requests | about 41% |
| MOVE no-effect requests | about 38% |
| avoidable PASS | 5,978 requests |
| terminal mature-but-unharvested value | about 13.4% of final score |
| estimated day-end overflow | about 3.8% of final score |

These numbers are evidence of an execution bottleneck, not proof that every
macro expansion strategy is economically good. Execution V2 must separate
the two effects.

## 3. Required hourly execution pipeline

Every observation must follow this order:

```text
1. Parse the current observation.
2. Reconcile the previous action against the new observation.
3. Mark completed, invalid, failed, blocked, and expired intents.
4. Generate all currently legal unit tasks.
5. Add task dependencies for transport and multi-step work.
6. Estimate route cost and remaining time.
7. Remove tasks that cannot finish before their deadline.
8. Globally assign units to tasks with unique reservations.
9. Re-check action preconditions immediately before emitting actions.
10. Validate the submission at the existing boundary.
11. Save intent and expected effect for the next observation.
```

The scheduler must re-plan from the new observation every hour. A continuity
bonus may preserve a task only while that task remains valid and feasible.

## 4. Functional requirements

### EXE-001: Unified task model

Extend the existing `Task` model only as needed. It must represent:

```text
task_id
kind
target
action
crop or item when applicable
economic value
deadline_step
exclusive resource key
estimated work steps
completion / validity kind
task source: FIELD, TRANSPORT, ANIMAL, BUILD, MAINTENANCE
```

Do not store lambdas, open file handles, or non-serializable environment
objects in a task. Use named completion and validity logic.

At minimum, support these task kinds in one scheduling model:

```text
WATER, HARVEST, PLANT, DIG,
PICKUP, DROP,
BUILD_COOP, BUILD_PASTURE, PLACE,
FEED, CARE, COLLECT_FERTILIZER, FERTILIZE
```

Market orders remain owned by `farm_agent.economics`; unit tasks may express
their dependency on a purchase, but must not spend money themselves.

### EXE-002: Unique target and resource reservations

Within one hourly decision:

```text
one tile may have at most one direct task;
one animal may have at most one care/feed task;
one empty position may have at most one plant/build/place task;
one seed or Shed item may not be reserved beyond available quantity;
one structure slot may not be reserved by multiple units.
```

The existing `SchedulingLedger` and `used_targets` behavior must be retained
and extended to resources. Add tests for every reservation type.

### EXE-003: Complete validity checks before action emission

The scheduler itself, not only `validation.py`, must verify:

```text
WATER: target is still an unwatered managed plant;
HARVEST: target still has positive yield units and is mature;
PLANT: target is empty, seed is available, and the crop can be completed;
DROP: unit carries an item and is at a legal Shed access position;
PICKUP: the requested item exists in the Shed and the unit has capacity;
FEED: unit carries feed and target animal is not fed today;
FERTILIZE: unit carries fertilizer and target still needs it;
BUILD / PLACE: target and required structure state are still valid.
```

An invalid proposal must be re-planned, not merely converted to `PASS` by the
last validator.

### EXE-004: Time-feasibility filter

Before assigning a task, require:

```text
route_steps + action_steps + required_follow_up_steps
    <= steps remaining before the task deadline
```

Use the real `current_step = day * 24 + hour` and the existing final season
step `719`. Account for:

```text
end-of-day position reset;
HARVEST followed by DROP;
PICKUP followed by delivery;
season-end liquidation;
late-hour movement that cannot finish;
crop maturity and harvest cutoffs.
```

Do not start a route in hour 22 if it cannot reach and execute the task before
the applicable deadline.

### EXE-005: Unified task assignment

The normal V2 path must not let the global scheduler and the fallback planner
independently compete for the same unit or target.

It is acceptable to keep `plan_unit_action()` as a legacy fallback, but V2
must make the conflict explicit and test it. A unit assigned a global task
must not also receive a fallback task in the same hour.

### EXE-006: Multi-step task chains

Represent or explicitly track these dependencies:

```text
HARVEST -> carry product -> DROP -> SELL
PICKUP animal -> PLACE
PICKUP WHEAT -> FEED
PICKUP FERTILIZER -> FERTILIZE
BUILD structure -> BUY animal -> PICKUP -> PLACE
```

A chain must not permanently lock a unit. If an upstream task becomes invalid,
cancel the downstream intent and re-plan.

### EXE-007: Transport and Shed handling

Carrying units must be considered by the same execution planner. Transport
priority must depend on:

```text
inventory value;
Shed remaining capacity;
time until day end;
time until season end;
overflow risk;
whether the next useful task is reachable after delivery.
```

Do not optimize only `DROP` request count. Measure whether the drop changed the
actual inventory/Shed state and whether it prevented terminal loss.

### EXE-008: Execution feedback

Extend the in-process memory or an isolated execution state so the next hour
can classify the previous intent as:

```text
CONFIRMED
FAILED_PRECONDITION
BLOCKED_MOVE
EXPIRED
CANCELLED
PARTIAL
```

After a failed action:

```text
do not repeat the identical failed action indefinitely;
invalidate stale task state;
retry only if the precondition is true again;
try an alternative route after a blocked move;
clear all episode state on episode reset.
```

### EXE-009: Route-effect handling

`farm_agent.routing` currently computes an in-bounds shortest route. V2 must
also use observed transitions to detect a movement that did not change the
unit position.

Requirements:

```text
record failed directed movement temporarily;
re-plan after a failed move;
do not repeat the same failed move indefinitely;
avoid pointless late-hour movement;
keep route behavior deterministic for the same state and memory.
```

Do not invent private environment rules. Use the observed board transition to
confirm whether movement succeeded.

### EXE-010: Endgame mode

Endgame behavior must be based on remaining time and task feasibility, not only
on a hard-coded day number.

When a new crop cannot complete its full chain before season end:

```text
stop generating its PLANT task;
prioritize HARVEST, DROP, and SELL for existing assets;
reject low-value DIG, BUILD, or long-distance tasks;
report all remaining expired or infeasible tasks.
```

## 5. Execution metrics

Do not use `non-PASS rate` as the primary metric. A meaningless MOVE is still
not useful work.

For every episode report:

```text
confirmed_nonpass_rate
water_no_effect_rate
harvest_no_effect_rate
plant_no_effect_rate
move_no_effect_rate
feasible_avoidable_pass_rate
productive_confirmed_per_unit_hour
duplicate_target_count
resource_overreservation_count
expired_task_count
terminal_unharvested_ready_value
terminal_unit_inventory_value
terminal_shed_unsold_value
day_end_overflow_value
idle_tile_days
final_score
```

`feasible_avoidable_pass_rate` must not count work that could not actually be
completed before its deadline. If the current auditor cannot distinguish this,
extend the auditor before relying on the metric.

## 6. Tests

Add focused tests without requiring the official environment for every case:

```text
duplicate target is impossible;
resource reservations cannot exceed stock;
completed tasks disappear after refresh;
invalid tasks are cancelled;
continuity does not preserve an invalid task;
late tasks fail the feasibility filter;
hour 22 cannot start an impossible route;
final-day task deadline is at most 719;
failed movement causes re-planning;
HARVEST creates a transport intent;
full Shed does not cause repeated DROP;
episode reset clears routes, reservations, and intents;
same state plus same memory yields deterministic output.
```

Add fixed scenario tests for:

```text
one quadrant / 25 plots;
two quadrants / 40 plots;
two quadrants / 50 plots;
four quadrants / 75 plots;
```

Each scenario must include simultaneous unwatered plants, simultaneous mature
plants, carrying units, Shed pressure, and late-hour decisions.

## 7. Hard correctness and performance gates

The following are minimum targets, not reasons to hide failures in the
validator:

| Metric | Target |
|---|---:|
| agent errors | 0 |
| legal action rate | 100% |
| duplicate target assignments | 0 |
| resource over-reservation | 0 |
| WATER no-effect | <= 5% |
| HARVEST no-effect | <= 5% |
| PLANT no-effect | <= 5% |
| MOVE no-effect | <= 8% |
| feasible avoidable PASS | <= 3% |
| direct-work success rate | >= 95% |
| decision p99 latency | <= 100 ms locally |

Endgame targets:

```text
terminal unharvested-ready value / final score:
    median <= 3%, p90 <= 8%

day-end overflow / final score:
    median <= 1%
```

If the targets cannot be reached without reducing score, record the trade-off
and do not claim promotion.

## 8. Matched promotion experiment

Compare legacy execution and V2 under exactly matched:

```text
5 modern frozen opponents;
5 seeds;
seat 0 and seat 1;
same high-level policy;
same environment version.
```

V2 may be promoted only if:

```text
all correctness gates pass;
execution metrics improve materially;
terminal loss decreases;
mean score does not regress;
p10 / worst-20% score does not materially regress;
all agent errors remain zero.
```

Improved action utilization alone is not enough. A strategy that performs more
actions but earns less is not an accepted execution improvement.

## 9. Files and delivery

Preferred implementation files:

```text
farm_agent/tasks.py
farm_agent/planning.py
farm_agent/routing.py
farm_agent/memory.py
farm_agent/effect_audit.py
tests/test_execution_scheduler_v2.py
experiment_agents/k013_execution_v2.py
```

An isolated `farm_agent/execution.py` is acceptable if it avoids duplicate
task logic and respects the dependency direction in `docs/ARCHITECTURE.md`.

Do not modify in this task:

```text
main.py promoted entrypoint;
high-level EA genome or surrogate;
market economic coefficients;
opponent private-state assumptions;
online LLM/API behavior.
```

Required delivery:

```text
implementation;
unit and scenario tests;
legacy-vs-V2 matched report;
action-effect audit;
terminal-loss audit;
latency report;
changed-file list;
known limitations;
explicit promotion-gate verdict.
```

The central acceptance statement is:

> Execution V2 is successful only when each requested action is more likely to
> produce a real, timely, economically useful state transition. A higher
> number of non-PASS actions by itself is not success.
