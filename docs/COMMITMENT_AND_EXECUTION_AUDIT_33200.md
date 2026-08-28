# Commitment and execution audit — 2026-08-28

This document records two evidence-gated checks performed before changing the
promoted submission entry point. Neither experiment authorizes a `main.py`
change on its own.

## A. Three-day plan commitment ablation

**Question.** Does preventing daily plan switching improve long-horizon execution?

**Comparison.** The production daily selector was matched against an experimental
selector that holds its selected plan for three days and only switches when its
analytical score improves by at least 500.

**Protocol.** 24 games: two frozen high-throughput notebook opponents
(`v16_premium_market`, `v17_market_storage`), seeds 33200–33202, both seats,
and both variants. There were no agent errors.

| Variant | Games | Mean final score | Mean score difference | Wins |
|---|---:|---:|---:|---:|
| Daily selector | 12 | 27,128.25 | -99,999.00 | 0 |
| Three-day commitment | 12 | 26,975.17 | -100,575.00 | 0 |

**Decision: reject promotion.** The committed version lost 153.08 final-score
points on this small matched sample and did not improve any win/non-loss metric.
Keep `PlanCommitment` only as an experimental interface. Do not search commitment
duration with EA until the execution layer can reliably finish reachable work.

Raw report: `reports/commitment_ablation_33200.json`.

## B. Execution throughput audit

**Question.** Are low final scores mostly a strategic-plan issue, or does the
executor leave attainable work undone?

**Protocol.** Eight episodes of the current `main.py`: V16 and V17 frozen
opponents, seeds 33210–33211, both seats. Actions were aligned with their
observed next state before classifying effects.

| Metric | Result |
|---|---:|
| Confirmed moves | 23,195 |
| Confirmed productive actions | 9,307 |
| Productive share by episode | 18.6%–25.2% |
| PASS actions where work was still reachable that day | 7,676 |
| PASS actions with no visible work | 83 |
| PASS actions where work existed but was no longer reachable that day | 570 |
| No-effect WATER requests | 7 / 6,777 |
| No-effect PICKUP requests | 1 / 50 |

**Decision: execution is the current primary bottleneck.** The legality layer
is mostly sound; failed primitive actions are rare. The substantial problem is
allocation: workers pass despite reachable tasks, while many worker-hours are
spent moving. "Make every worker move" is not a sufficient objective; the next
intervention must convert reachable work into completed valuable work without
repeating the already-rejected blanket transport rule.

Raw reports:

- `reports/execution_trace_main_33210.json`
- `reports/execution_pass_audit_main_33210.json`

## Next evidence gate

Implement an **experimental value-gated action-chain scheduler** only outside
`main.py`:

1. Retain persistent global assignments for a worker while their task remains feasible.
2. Permit a transport override only when the carried inventory has a greater
   recoverable value than the best reachable field task it displaces.
3. Fill a PASS with the best feasible task only when its route plus action can
   finish before midnight.
4. Measure completed task kinds, productive share, reachable-PASS count, final
   score, and score difference in matched games.
5. Promote only if it improves both final score and throughput metrics on
   held-out seeds. A lower PASS rate by itself is not a promotion criterion.

## C. Value-gated action-chain smoke result

The first implementation changes only the relative value of globally feasible
tasks: FEED (1.35), animal service (1.15), crop recovery (1.10), planting
(1.00), and clearing capacity (0.65). It also enables existing feasibility and
target-reservation checks. It does not force transport, alter routes, or touch
`main.py`.

**Smoke protocol.** Eight matched games: V16/V17 opponents, seeds 33220–33221,
both seats. No agent errors.

| Variant | Mean final score | Mean score difference | Worst 20% final score |
|---|---:|---:|---:|
| Daily selector | 24,202.88 | -117,595.12 | 20,581.00 |
| Value-gated chains | 25,188.75 | -112,359.38 | 21,855.00 |

This is a **positive but insufficient** signal: mean final score improved by
985.87 and mean margin by 5,235.75, while the margin P10 worsened. The next
step is a fresh three-seed, 24-game confirmation and an action-value trace of
the experimental agent. No promotion decision is permitted from this smoke
sample.

## D. Value-gated action-chain confirmation

The fresh 12-game confirmation used seeds 33230–33232 with the same two
opponents and both seats.

| Variant | Mean final score | Mean score difference | Worst 20% final score |
|---|---:|---:|---:|
| Daily selector | 26,575.92 | -112,646.67 | 21,428.67 |
| Value-gated chains | 26,805.00 | -115,186.75 | 22,368.00 |

Combining the smoke and confirmation gives 20 matched conditions:

| Measure | Result |
|---|---:|
| Mean own-score delta | +531.80 |
| Median own-score delta | +163.50 |
| Positive / negative own-score conditions | 11 / 9 |
| Mean score-difference delta | +570.25 |
| Median score-difference delta | -583.00 |
| Positive / negative margin conditions | 10 / 10 |

**Decision: retain as an unpromoted candidate; do not tune multipliers yet.**
The effect is too small and inconsistent for a submission promotion or a
larger EA search. The relevant next experiment is diagnostic: identify why a
unit with reachable visible work still receives PASS, then test a targeted
fallback against that specific failure mode.

Raw reports:

- `reports/value_gated_chain_ablation_33220.json`
- `reports/value_gated_chain_ablation_33230.json`

## Test note

The repository suite reached 234 tests. Four `test_data_infrastructure` errors
are caused by the Codex filesystem sandbox denying writes and cleanup inside
`TemporaryDirectory`, including after redirecting `TEMP`; they are not agent
assertions or environment-action failures. Focused unit tests for the new
commitment and action-chain interfaces passed before this audit. Re-run the full
suite in the user's ordinary local terminal before a commit.
