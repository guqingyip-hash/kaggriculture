# Long-Term Route: Two-Layer Optimization Agent and Submission Portfolio

## Non-negotiable separation

There are two different systems and they must not be merged by accident.

1. **Research / Optimization Agent** runs offline EA, surrogate training,
   counterfactual and matched experiments, trace collection, and ablations. It
   is allowed to be slow and produces data plus candidate policies.
2. **Competition Submission Agent** is lightweight and deterministic. It
   contains only a small portfolio of promoted complete strategies, an early
   public-context gate, a validated executor, and action validation. It does
   not train, run EA, or make unrestricted online policy changes.

Frozen high-score external agents are benchmark opponents only. They may test
our policies, but their source code/atomic actions are not copied into the
research policy generator or surrogate labels.

## Single-agent research loop

The research objective is the long-horizon outcome:

```text
J(G, E, z)
```

where `G` is a macro-policy genome, `E` is an execution genome, and `z` is a
versioned environment context (seed, Town, market, opponent, seat).

### Alternating data-generating loop

```text
Fix E_t
  -> generate diverse G (strong, weak, crossover, local mutation, limited exploration)
  -> real rollouts and trajectory labels
  -> train S_macro(G | E_t)
  -> select representative macro policies: high ceiling, robust, diverse, failure modes

Fix representative G
  -> generate E profiles / execution genomes
  -> matched rollouts under the same seed, opponent and seat
  -> train S_exec(E | G, z) on execution residuals and trace facts
  -> choose E_(t+1)

Repeat macro search under E_(t+1)
```

Good, mediocre, bad, and failed rollouts are all retained. A surrogate needs
failure modes (cash starvation, unmet task capacity, missed maturity, bad
market timing), not only winning examples.

Every label must bind the genome schema, compiler, executor schema/profile,
objective, environment version, seed, seat, opponent, and data hash. A macro
surrogate trained under E2 must not silently be reused as if it were trained
under E3.

## Submission portfolio after research promotion

The submission agent receives a small set of independently validated routes,
not the whole EA population. Typical roles are:

- robust default cashflow/livestock route;
- high-ceiling livestock/high-value-crop route;
- diversified livestock route;
- market-hold route;
- supply-avoidance/counter route.

It observes only public early-game state: opponent hiring, land purchases,
animal purchases, seed purchases, public field crop counts, public prices and
Town information.

```text
day 0--2: collect public early context
day 2--3: choose one policy arm only when evidence clears a threshold
day 4--19: preserve the selected capital route; allow only bounded local tuning
day 20--29: market-aware recovery and liquidation
```

Allowed post-selection tuning: a small crop-count adjustment, product-level
selling threshold, market-order priority, transport priority, or deferral of a
low-margin hire/land decision. It may not replace the core animal/capital route
because of a weak single-hour signal. Hysteresis and a robust-default fallback
are required.

## Multi-agent extension (later, not current training)

Only after the single-agent macro/execution loop is empirically useful, expand
the objective from `J(G, E, z)` to `J_i(G_i, E_i, G_-i, E_-i, z)`. The initial
multi-agent research questions are role specialization, market competition,
cooperation/resource allocation, and emergent behavior. Do not start this
until the single-agent data schema and attribution gates are stable.

## Morning work plan

1. Audit V16/V17 *outcomes as benchmark traces*, not as imported policy: make
   a daily asset-gap table against our V4 routes (cash, workers, land, animals,
   crops, shed, sale timing).
2. Convert the gap table into testable self-generated V5 macro hypotheses and
   extend only the relevant genome fields/constraints.
3. Freeze executor E2 for the next macro round; define a stratified generator
   that deliberately includes good, middling and bad policy regions.
4. Run a small V5 macro smoke before any long collection. Require legality,
   zero agent errors, trajectory records, and no duplicate policy IDs.
5. Start the long macro collection only after the smoke gate. Then train
   `S_macro(G | E2)` from the new labels and keep V4 as compatible historical
   data only when the domain key matches.
6. After that macro round, choose representative strategies and start the
   matched execution panel; train `S_exec(E | G, z)` separately.

## Three-day island-EA and uncertainty-surrogate milestone

This is a required near-term milestone for the single-agent research loop.
The surrogate must be used **inside** the EA loop, but only after a real-data
bootstrap. It must never pre-filter a population when there is no empirical
support for the current genome/executor domain.

```text
bootstrap real labels
  -> fit regression/classification/ranking ensemble
  -> estimate uncertainty from ensemble disagreement
  -> surrogate-assisted island EA
  -> real rollout and archive update
  -> retrain ensemble
```

The first implementation uses four logical islands and eight rollout workers:

```text
I1: transferred mechanisms       I2: livestock/compound production
I3: crop/market/recovery          I4: random, boundary and interaction search
```

The islands share one genome schema, global real-label archive and uncertainty
ensemble. They retain separate search distributions, use frozen-gene masks for
causal experiments, and exchange only a small number of complete elite genomes
on a fixed migration interval. Four islands are the search topology; eight
workers are only the evaluation parallelism.

### Three-day acceptance plan

```text
Day 1: implement island populations, frozen masks, 4-worker correctness
       smoke, then 8-worker benchmark; no surrogate filtering before bootstrap.

Day 2: collect a stratified real bootstrap, train a 20-member ensemble,
       add mean/uncertainty/win/diversity acquisition with protected quotas,
       and verify that frozen genes remain unchanged.

Day 3: run one complete four-round cycle, audit labels and migrations,
       select one robust global incumbent, and compare it against the fixed
       baseline on held-out seeds/opponents.
```

The three-day target means a tested and measurable first version of this
loop, not a guarantee of a 120k strategy or a medal. The competition agent
remains deterministic and does not call the surrogate or LLM at runtime.
