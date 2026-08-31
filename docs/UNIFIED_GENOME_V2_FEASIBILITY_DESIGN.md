# UnifiedPolicyGenome V2: Economic Feasibility Design

## Why V1 is not hard-clamped by nominal opening cost

The Stage A observational analysis found that the top ten V1 strategies had a
higher nominal opening commitment (animals + feed reserve + day-zero land) than
the full population: 8,705 versus 6,488. A simple rule such as “reject every
genome whose target animals cost more than initial cash” would therefore erase
some observed winners. Target counts are long-horizon intentions; the market
queue, availability, order cap, land timing, and cash constraints determine
what is actually bought.

Therefore V2 must not use a static total-cost cutoff. It needs a temporal
feasibility model.

## V2 additions (new schema, after Stage B finishes)

```text
animal_purchase_start_day
animal_max_daily_purchase
animal_min_cash_after_purchase
```

They will map to `AnimalPlan` and the market order generator. This makes a
target herd an explicit staged investment rather than an accidental attempt to
buy the full herd on the first eligible day.

## Feasibility checks

Each candidate will be passed through the same order priorities as
`market_actions`, using simulated daily cash ledgers for the first 3–5 days:

```text
sell orders
→ land purchase
→ bounded animal purchase
→ feed reserve
→ fertilizer
→ seed purchase
→ hires
```

The model emits soft penalties and diagnostic labels rather than deleting a
genome solely for an ambitious target:

```text
cash_floor_breach
feed_unaffordable
seed_starvation
land_starvation
workload_overcommitment
market_order_cap_pressure
```

Only impossible state representations are hard-repaired (negative counts,
over-board crop area, invalid day ordering). Economic stress is a ranking and
surrogate feature, because Stage A shows that high long-horizon commitments
can still be successful.

## Evidence before promotion

V2 will be introduced only after the Stage B multi-seed/multi-opponent data is
available. A matched V1 versus V2 experiment must compare identical parent
strategies with and without staged-purchase controls on unseen seeds. V2 is
accepted only if it improves lower-tail margin or reduces diagnosed cash/feed
failures without erasing the observed high-margin strategy family.
