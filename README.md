# Kaggriculture Agent

First Kaggle simulation project and the practical track for studying:

- autonomous agents;
- evolutionary computation;
- strategy optimization;
- multi-agent coordination;
- transfer across opponents and random seeds;
- later, cell-inspired adaptation and emergent specialization.

## Current status

K-001 through K-004 are complete and K-005 is in progress. The promoted
deterministic policy manages four wheat and four carrot plots and hires up to
three hands per day through day 25. K-005 has added
daily worker hiring and a shared multi-unit scheduler with target reservation,
shared seed accounting, and over-planting protection.

Production code is split into farm_agent/models.py, board.py, planning.py, and
controller.py. main.py remains the stable competition entry point and
compatibility facade. See docs/ARCHITECTURE.md before adding a component.

## Competition dates

- Entry deadline: 2026-09-23, 23:59 UTC
- Final submission deadline: 2026-09-30, 23:59 UTC

Accept the competition rules before the entry deadline.

## Current research milestone

K-005 is measuring the marginal value and utilization of hired hands before
worker parameters are added to the evolutionary genome. The default policy is
not replaced by a smoke-test winner.

The K-004 evolutionary search remains reproducible:

    python scripts/evolve_policy.py --population 4 --generations 2 --train-seeds 1 --held-out-seeds 2

Search reports are stored under the ignored local `runs/` directory. Smoke
search winners are not automatically copied into the submission policy.

## Commands

Run the complete test suite:

    python -m unittest discover -s tests -v

After installing the Kaggle environment, run a local episode:

    python scripts/run_local.py --seeds 5

To save replays as well:

    python scripts/run_local.py --seeds 5 --save-replay

Run the K-003 official opponent-pool evaluation:

    python scripts/evaluate.py --seeds 3

The evaluator tests every requested opponent in both seats and writes a
timestamped JSON report under the ignored local `runs/` directory.

Compare a challenger against the immutable K-002 champion stored at Git
revision `2bce896`:

    python scripts/evaluate.py --opponents k002_champion --seeds 5

Controlled crop challengers live under `experiment_agents/`. For example:

    python scripts/evaluate.py --agent experiment_agents/mixed2x2.py --opponents k002_champion --seeds 20

The evaluator stops on captured agent errors, so broken wrappers cannot be
mistaken for valid low-scoring strategies.

Run the staged multi-component screen:

    python scripts/sweep_components.py --screen-seeds 1 --final-seeds 3 --top 5

This jointly compares crop templates, worker counts, and hiring cutoffs. The
first-stage and finalist seeds are disjoint, and reports are written under
runs/.

Measure requested-action utilization by unit role:

    python scripts/analyze_utilization.py --policies balanced3 fast2 --seeds 3

## Project rules

- Never commit Kaggle credentials or API tokens.
- Keep a deterministic rule-based baseline.
- Evaluate both player seats and multiple random seeds.
- Compare methods under the same episode budget.
- Record failed ideas, not only successful submissions.
- Do not copy public competition agents as original work.
- External submissions require explicit user approval.
