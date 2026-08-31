# Unified V2 Experiment Protocol

## Purpose

V2 is the first schema used for surrogate-assisted search over both economic
policy and a small set of interchangeable execution profiles.  It is separate
from `unified_v1`: historical V1 labels remain reproducible but must not be
silently mixed into V2 surrogate training.

## V2 genome boundary

The genome controls long-horizon economic rules, not individual movement
directions.  The executor turns shared task intent into validated atomic
actions.

| Component | V2 controls |
| --- | --- |
| Crops | Five crop targets, planting stop day, harvest offset |
| Livestock | Species targets, first/last purchase day, daily purchase cap, post-purchase cash floor, feed reserve |
| Labour | Maximum hands, hire cash floor, independent operating reserve, final hiring day |
| Land | Target quadrants, date window, cash floor, occupancy threshold, post-purchase seed budget |
| Market | Product-specific minimum sale price ratios, shed pressure, liquidation day, impact sorting |
| Fertilizer | Enablement, stock, purchase price, target crops |
| Execution | Profile id, transport start day, productive-hours estimate, persistent-task bonus |

## Execution profiles

| Id | Behaviour |
| --- | --- |
| `E0_local` | Local fallback planner only |
| `E1_deadline_reservation` | Global task queue with feasible deadlines and target reservation |
| `E2_transport_chain` | E1 plus transport priority and declarative value-gated chains |
| `E3_quadrant_workload` | E2 plus quadrant assignment and workload-based hiring |

All profiles use the same `ExecutionPlugin` contract and output the same
validated Kaggriculture action bundle.  Replacing a profile must not change
the economic intent supplied by the V2 genome.

## Data rules

Every V2 label records:

```text
policy_schema_version
executor_id / executor_version
complete genome
opponent, seed, seat
terminal own score, opponent score, score difference, outcome
agent_error_turns
partition labels
```

V1 and V2 labels are separate datasets.  V1 can later be used only as an
explicitly versioned transfer prior after a documented schema mapping.

## Required gates before long collection

1. Unit contracts pass for every V2 gene and every execution profile.
2. A real-environment smoke set has exactly its manifest episode count.
3. `agent_error_turns_total == 0` in smoke labels.
4. Labels contain only `policy_schema_version == unified_v2`.
5. Smoke contains at least two execution profiles and both opponents.

Only after these gates should a long collection manifest be frozen.
