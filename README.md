# Kaggriculture Agent

First Kaggle simulation project and the practical track for studying:

- autonomous agents;
- evolutionary computation;
- strategy optimization;
- multi-agent coordination;
- transfer across opponents and random seeds;
- later, cell-inspired adaptation and emergent specialization.

## Current status

K-001 has started. The repository contains a minimal valid agent that always
passes, a dependency-free contract test, and a local runner that will save the
first replay after the Kaggle environment is installed.

## Competition dates

- Entry deadline: 2026-09-23, 23:59 UTC
- Final submission deadline: 2026-09-30, 23:59 UTC

Accept the competition rules before the entry deadline.

## Tomorrow's first steps

1. Create and activate a Python virtual environment.
2. Install `requirements.txt`.
3. Run the contract test.
4. Run `scripts/run_local.py` against the built-in random agent.
5. Inspect the saved replay.
6. Read the official observation and action schema.
7. Replace the pass-only behavior with one small farming loop.

## Commands

Run the dependency-free test:

    python -m unittest -v tests/test_agent_contract.py

After installing the Kaggle environment, run a local episode:

    python scripts/run_local.py

## Project rules

- Never commit Kaggle credentials or API tokens.
- Keep a deterministic rule-based baseline.
- Evaluate both player seats and multiple random seeds.
- Compare methods under the same episode budget.
- Record failed ideas, not only successful submissions.
- Do not copy public competition agents as original work.
- External submissions require explicit user approval.
