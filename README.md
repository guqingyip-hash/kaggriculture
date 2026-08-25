# Kaggriculture Agent

First Kaggle simulation project and the practical track for studying:

- autonomous agents;
- evolutionary computation;
- strategy optimization;
- multi-agent coordination;
- transfer across opponents and random seeds;
- later, cell-inspired adaptation and emergent specialization.

## Current status

K-001 through K-003 are complete. The current deterministic baseline manages
two wheat and two carrot plots, waters them, harvests at the configured ages, returns
inventory to an official shed-access tile, and sells stored wheat. The test
suite checks the observation/action contract and the local runner evaluates
multiple seeds in both player seats.

## Competition dates

- Entry deadline: 2026-09-23, 23:59 UTC
- Final submission deadline: 2026-09-30, 23:59 UTC

Accept the competition rules before the entry deadline.

## Next milestone

K-004 will use evolutionary search over crop allocation and timing parameters,
while preserving the frozen K-003 opponent pool and held-out evaluation seeds.

Run the small K-004 pipeline smoke search:

    python scripts/evolve_policy.py --population 4 --generations 2 --train-seeds 1 --held-out-seeds 2

Search reports are stored under the ignored local `runs/` directory. Smoke
search winners are not automatically copied into the submission policy.

## Commands

Run the dependency-free test:

    python -m unittest -v tests/test_agent_contract.py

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

## Project rules

- Never commit Kaggle credentials or API tokens.
- Keep a deterministic rule-based baseline.
- Evaluate both player seats and multiple random seeds.
- Compare methods under the same episode budget.
- Record failed ideas, not only successful submissions.
- Do not copy public competition agents as original work.
- External submissions require explicit user approval.
