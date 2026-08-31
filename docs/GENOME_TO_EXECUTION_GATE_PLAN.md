# Strategy Search to Execution Gate Plan

## Decision

The current priority is to build a library of complete, high-cash strategy
experts.  The agent must not switch macro routes greedily every hour.  A later
selector will choose one route from observable early context and the execution
layer will commit to making that route real.

## What `early context` means

Early context is information observable **before** a macro-route commitment is
made, not the eventual outcome and not hidden opponent state.  Examples are:

- initial Town shops, public market prices and inventory;
- opponent's Day 0--1 hires, land unlocks, visible crop/animal mix and market
  orders;
- our own initial capital, land and task capacity.

It will later feed `context -> strategy expert`, not `context -> hourly action`.

## Search budget before execution work

After the current V3 collection completes, run at most two further
evidence-driven genome-search rounds:

1. **Search-4:** use V3 labels to update the surrogate and search around the
   verified stable/high-upside policy families.
2. **Search-5:** one final targeted search only if Search-4 produces either a
   meaningful held-out improvement or a new robust policy family.

Do not add a genome field unless it changes compiled policy, generated tasks,
and legal atomic actions.  New fields without all three are dead genes.

## Freeze criteria

Freeze the strategy genome and move primary effort to execution when all are
true:

- at least three distinct, held-out high-cash strategy families exist;
- no new search round provides a material robust-score improvement over the
  previous round;
- each retained family has a readable 30-day compiled contract;
- every high-impact genome field has an action-level A/B test.

This freezes the *main search budget*, not the historical strategy archive.
Every current policy result is conditional on `E2_transport_chain`.  A policy
that is weak under E2 may become strong under a later executor, so all evaluated
genomes, their source labels and seed-level outcomes remain recoverable.

## Execution-layer phase

The execution phase optimises policy *realisation*, not macro-route selection:

1. compile route targets into budgets, reservations, deadlines and action
   chains;
2. assign continuous work to farmer and hands with travel-aware scheduling;
3. measure useful work, reachable-work PASS, delayed harvest, missed feed and
   terminal inventory loss;
4. run matched ablations of execution profiles under fixed macro strategies;
5. only promote an execution change when it improves cash or robustness across
   multiple retained strategy families.

### Strategy--executor interaction gate

Before declaring a new executor broadly better, evaluate it against the old E2
executor on a stratified policy archive: current elite policies, near-miss
policies, diverse rejected policies and negative controls.  Estimate
`cash(policy, new_executor) - cash(policy, E2)` on matched seeds.  If rank
correlation changes materially or revived rejected policies appear, re-rank the
archive with an execution-conditioned surrogate before any policy is retired.

## Context-aware selector comes later

After the expert library and executor are stable, collect matched data across
Town, market and frozen-opponent contexts.  Train a selector to choose a
complete strategy expert at an early commitment point, with limited emergency
replanning only for infeasible plans.
