# Evolutionary Transfer Optimization roadmap

Last updated: 2026-08-25  
Status: research design; no transfer claim has been validated yet

## Research question

Can knowledge from previous multi-agent resource competitions and public
Kaggriculture strategies reduce the target-environment evaluation cost and
produce a more robust Kaggriculture agent than target-only evolutionary search?

The intended contribution is not copying a winner. A valid ETO system needs:

- explicit source and target tasks;
- a transferable knowledge representation;
- a mapping into the target search space;
- a transfer operator;
- source-target relatedness or transfer-success estimation;
- negative-transfer detection and suppression;
- target-only and non-adaptive transfer controls.

## Terminology

- Offline transfer: knowledge is extracted before a Kaggriculture episode and
  used to initialize or guide target search.
- Online planning: the submitted agent searches candidate plans from the
  current observation. It does not mean internet access.
- ETO: previously acquired optimization knowledge helps a new target task.
- EMT/MFEA: multiple optimization tasks are solved together with cross-task
  evolutionary transfer.
- MFTO: related target forms or representations exchange useful knowledge.
- Negative transfer: imported knowledge makes target search slower or worse.

## Candidate source tasks

### Lux AI

Transferable themes:

- cooperative multi-unit allocation;
- centralized planning and decentralized execution;
- opponent belief and partial observability;
- region assignment and conflict resolution;
- vectorized self-play and meta-learning.

Do not directly transfer map rules, coordinates, or unit actions.

Primary source:

- https://github.com/Lux-AI-Challenge/Lux-Design-S3/

### Kore 2022

Transferable themes:

- long-horizon resource investment;
- Alpha versus frozen-Beta development;
- planning under delayed returns;
- replay-based imitation of top agents;
- resource transport and endgame conversion.

Primary sources:

- https://github.com/itswin/Kore-2022
- https://github.com/khanhvu207/kore2022
- https://www.kaggle.com/competitions/kore-2022

### Halite and related resource games

Transferable themes:

- spawn/worker marginal return;
- harvesting and return-to-base scheduling;
- spatial resource value;
- opponent collision/intention prediction;
- endgame liquidation.

Exact implementations and licenses must be identified before use.

### Public Kaggriculture agents and replays

Transferable themes:

- economic progression;
- crop, animal, Town, land, and labour timing;
- market timing;
- public-meta trajectories;
- real opponent behavior clusters.

Public source code is frozen only when its license permits reuse. Replay-derived
behavior clones must be labeled as approximations, not original agents.

Initial public inventory (2026-08-25):

| Source | Type | License | Transferable content |
|---|---|---|---|
| Amey-Thakur/KAGGLE-COMPETITIONS Kaggriculture writeup | strategy documentation | CC BY 4.0 (attribution required) | livestock compounding (8 cows + 4 sheep), sequential market-order priority, Town front-running, sparse shop routing, public-baseline benchmark names |
| deepeshumrao/kaggriculture-agent | contract-first agent + local simulator | MIT | observation contract tests, simulator harness pattern |
| jayparsana05/Kaggriculture | observation-format notes | no license file; read-only reference | observation schema documentation |
| Kaggle competition Code tab | high-vote notebooks | per notebook | requires manual enumeration; each notebook's license is recorded on its Knowledge Card |

Public-agent knowledge has three immediate uses before any cross-competition
transfer:

1. Opponent pool enrichment. Freezing public bots (license permitting) or
   labeled behavior-clone approximations directly attacks the correlated
   blind-spot risk of locally authored opponents.
2. Imitation corpus for Gate 2. Replaying public agents generates candidate
   trajectories across diverse strategies; rows still require the Gate 1 label
   audit before any training claim.
3. Strategy primitives. Each idea (livestock compounding, market-order
   priority, Town front-running) becomes a Knowledge Card and an ablation,
   not a blind copy.

All public artifacts must be re-validated under the installed environment
version. Historical margins from older environment releases (for example
pre-1.32.7 scarcity economics) are not comparable evidence.

### Locally supplied notebook artifacts

The two user-selected notebooks are now available locally and were statically
unpacked under `Desktop/数学建模训练/kaggriculture-integrated-agent`. Kaggle API
authentication is no longer required to inspect them. Their license and
redistribution status still require verification, so the extracted code is
reference material and an unpromoted frozen expert, not project source.

Verified findings:

- Adaptive Shop Guard contains five 719-action macro routes and 11 bundled
  modules. Its active configuration uses shop-aware route selection,
  bakery-capital conditions, clone/opponent market pre-emption, execution
  repair, and terminal handling. Bundled market-maker and exposure modules are
  disabled in the inspected configuration.
- Adaptive Public-State Multi-Route embeds Moon, Mutoy, and Munib experts,
  keeps stateful experts synchronized, routes on public opponent/shop evidence,
  and supports a market-only delta overlay. Its second-YARN patch demonstrates
  the requirement that a route may not diverge before the evidence used to
  select it is observable.
- Both artifacts are replay-derived expert systems with online guards, not
  learned universal planners. Their primary value is as expert proposals,
  opponent-pool members, imitation sources, and component-level ablation
  targets.
- Static structure and one saved smoke run are not strength evidence. Both
  agents require environment-1.32.7, both-seat, multi-seed, modern-pool
  validation before any integration claim.

The concrete integration sequence and the boundary between the online
Optimization Agent and offline ETO are documented in
`docs/OPTIMIZATION_AGENT_INTEGRATION_ROADMAP.md`.

## Transferable knowledge types

### Strategy primitives

```text
expand
harvest
transport
stockpile
liquidate
diversify
specialize
exploit
control risk
```

These are mapped to target mechanics. For example, expansion may mean building
a shipyard in Kore but buying land or hiring hands in Kaggriculture.

### Architecture

```text
observe
  -> generate candidates
  -> estimate long-term value
  -> allocate units
  -> validate and execute
```

### Evolutionary knowledge

- elite individuals;
- useful gene linkages;
- crossover and mutation operators;
- repair rules;
- operator success histories;
- population diversity patterns;
- behavior descriptors and niches.

### Surrogate representation

Use cross-domain macro features rather than game-specific action names:

```text
remaining horizon
current capital
production capacity
expansion cost
resource diversity
future yield
transport workload
opponent pressure
liquidation urgency
risk
```

## Unified strategy genome

A first cross-task genome can use normalized, game-independent genes:

```python
StrategyGenome(
    expansion_aggression,
    reserve_ratio,
    production_diversity,
    worker_investment,
    harvest_priority,
    transport_priority,
    liquidation_time,
    opponent_sensitivity,
    planning_horizon,
    risk_aversion,
)
```

Each task owns an adapter:

```text
source solution
  -> normalized StrategyGenome
  -> Kaggriculture policy/proposal
  -> target repair
  -> target evaluation
```

The adapter must record information lost during mapping.

## Task descriptors and relatedness

A static task descriptor may include:

```python
TaskDescriptor(
    horizon,
    observability,
    unit_count,
    resource_types,
    market_coupling,
    spatial_importance,
    opponent_interaction,
    delayed_reward,
    action_branching,
)
```

Static similarity is only a prior. The main signal should be empirical transfer
success:

```text
inject source knowledge
  -> evaluate a small matched target batch
  -> compare with target-only offspring
  -> update source/context transfer probability
```

Relatedness may depend on context. Lux unit-allocation knowledge may help
labour-heavy openings but not premium-product market timing.

## Transfer mechanisms

### Elite initialization

Map source elites into legal target genomes, repair them, and seed only part of
the target population. Preserve random and target-native individuals.

### Operator transfer

Transfer successful mutation distributions, crossover linkages, or repair
patterns instead of full individuals.

### Module transfer

Transfer an expert such as unit allocation, long-horizon investment, transport,
or endgame liquidation behind a target-side interface.

### Surrogate transfer

Reuse a macro-state encoder and retrain the target prediction head. Compare
against training the same architecture from scratch.

### Adaptive source selection

Use a bandit, transfer-success posterior, task embedding, or MFEA-II-style
adaptive transfer parameter to choose source and transfer intensity.

## Negative-transfer control

Every transferred child or module should record:

```text
source task
source artifact/version
target context
transfer operator
pre-transfer parent fitness
post-transfer target fitness
evaluation budget
success/failure
```

Required safeguards:

- keep target-only offspring in every generation;
- cap the fraction of source-injected individuals;
- reduce transfer probability after repeated failures;
- evaluate source benefits on matched seeds, opponents, and seats;
- repair source genomes before target evaluation;
- fall back to target-only search under high uncertainty;
- never infer relatedness only from similar terminology.

## Recommended order

### ETO-1: within-Kaggriculture transfer

Treat opponent families and Town/market regimes as related tasks:

```text
melon rush
sheep economy
market dumping
Town adaptive
conservative control
different Town configurations
different market configurations
```

This is easier to validate because tasks share mechanics and representation.

### ETO-2: multi-form Kaggriculture search

Allow multiple solution forms:

- parameter vector;
- expert composition;
- program/rule tree;
- learned ranker;
- replay-derived progression.

Transfer behavior descriptors, modules, and elites between forms through a
shared macro-plan representation.

### ETO-3: cross-competition transfer

Add one source at a time:

1. Lux cooperative unit allocation;
2. Kore long-horizon capital planning;
3. Halite harvest/transport scheduling.

Run an ablation after every source. Do not combine all sources before individual
transfer effects are measured.

## Minimum experimental comparison

Use identical target evaluation budgets:

```text
A: target-only EA
B: random-source transfer
C: fixed best-source transfer
D: adaptive ETO
```

Report:

- target evaluations required to reach a win-rate threshold;
- final held-out win rate at equal budget;
- mean, P10, and worst-20% score difference;
- worst opponent-family win rate;
- transfer success by source and context;
- negative-transfer frequency and cost;
- wall-clock and surrogate cost;
- unseen opponent/Town generalization.

The central claim is supported only if adaptive transfer improves sample
efficiency or final robust performance over target-only EA.

## Knowledge Card template

Create one card per transferable idea:

```yaml
id:
source_task:
source_url:
author:
license:
artifact_version:
artifact_hash:

strategy_primitive:
source_problem:
source_representation:
source_evidence:

target_module:
target_context:
genome_mapping:
repair_required:
expected_benefit:
known_failure_modes:
negative_transfer_risk:

validation_experiment:
result:
decision: untested
```

Do not mark a card `positive transfer` until a matched target experiment
supports it.

## Evening study checklist

For each selected historical solution:

1. What state information does it use?
2. What decisions are tactical versus strategic?
3. How does it estimate long-term return?
4. How are multiple units coordinated?
5. How does it model the opponent?
6. Does it use search, imitation, RL, rules, or an ensemble?
7. How is the opponent pool constructed?
8. What is frozen during development?
9. Which knowledge is game-independent?
10. What would cause negative transfer to Kaggriculture?
11. What license governs code reuse?
12. What single ablation would test the transfer claim?

## Initial reading list

- Lux S3 official environment:
  https://github.com/Lux-AI-Challenge/Lux-Design-S3/
- Kore fifth-place agent:
  https://github.com/itswin/Kore-2022
- Kore replay imitation project:
  https://github.com/khanhvu207/kore2022
- Original MFEA paper:
  https://memetic-computing.org/publication/journal/Multifactorial_Evolution_ONLINE_VERSION.pdf
- MFEA-II adaptive transfer:
  https://memetic-computing.org/publication/journal/FinalSub.pdf
- Evolutionary multitasking research questions:
  https://arxiv.org/abs/2111.14463

## Proposed research statement

> Extract transferable strategy primitives, evolutionary operators, and
> surrogate representations from historical multi-agent resource competitions
> and public Kaggriculture agents; adaptively select and map them into
> Kaggriculture opponent/Town/market tasks; and suppress negative transfer using
> empirical source-context success estimates.

The strongest evidence would be faster convergence and higher held-out league
robustness than target-only EA under the same target-game budget.
