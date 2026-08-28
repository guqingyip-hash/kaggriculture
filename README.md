# Kaggriculture Optimization Agent

This repository contains a reproducible hybrid planning agent for the Kaggle
Kaggriculture environment. The stable upload entry is `main.py`; reusable
logic lives in `farm_agent/`; experiments and frozen opponents live outside
the submission path.

## Current submission

`K009_OPTIMIZATION_V5` is the promoted entry. At the start of each game day it
generates multiple legal crop, land, labour, selling, Town, scarcity, and
opponent-aware plans. A transparent economic score plus a short analytical
rollout ranks the plans. The selected policy is then executed through the
tested rule, routing, task, and validation layers.

The global persistent-task scheduler remains available as an experimental
operator. It is not enabled on the fixed baseline by default: a controlled
test showed that greater action activity can reduce profit.

## Reproduce

Use the project virtual environment from the repository root:

    .\.venv\Scripts\python.exe -m unittest discover -s tests -v

Build, hash, verify, extract, and smoke-test the exact upload archive:

    .\.venv\Scripts\python.exe scripts\build_submission.py

Run the modern opponent pool in both seats:

    .\.venv\Scripts\python.exe scripts\evaluate.py --modern-pool --seeds 3

Discover economic mechanisms and retain daily trajectories:

    .\.venv\Scripts\python.exe scripts\discover_mechanisms.py --suite full --seeds 1

Measure environment-confirmed work rather than requested non-PASS actions:

    .\.venv\Scripts\python.exe scripts\analyze_effects.py --seeds 1

Generate plan-ranking records with grouped train/validation/test partitions:

    .\.venv\Scripts\python.exe scripts\generate_dataset.py --seeds 2

Generated reports, datasets, and replays are local artifacts under ignored
directories. See `docs/K009_IMPLEMENTATION_REPORT.md` for the exact current
results and `docs/ARCHITECTURE.md` before extending the agent. Any coding
model must also read and update `docs/MULTI_MODEL_HANDOFF.md`.
The long-term medal target and multi-agent design are documented in
`docs/GOLD_MEDAL_STRATEGY.md`.
The historical-competition ETO research plan is documented in
`docs/ETO_TRANSFER_ROADMAP.md`.
The two unpacked expert agents, online Optimization Agent architecture, and
evidence-gated integration sequence are documented in
`docs/OPTIMIZATION_AGENT_INTEGRATION_ROADMAP.md`.

## Research rules

- Never commit credentials, tokens, generated replays, or private paths.
- Label every result with environment version, seed, seat, opponent, and Town.
- Compare challengers on matched held-out groups and lower-tail metrics.
- Treat a smoke test as pipeline validation, not evidence of generalization.
- Prefer useful state changes and final return over raw non-PASS rate.
- Keep learned models above the legality and validation boundary.
- Do not replace the promoted entry without an explicit promotion report.

## Competition safety

The build contains `main.py`, the complete `farm_agent` package, and a
manifest with SHA256 hashes, Git revision/dirty state, Python version, and
`kaggle-environments` version. The archive is automatically extracted into an
isolated directory and executed before it is considered valid.
