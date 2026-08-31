# Promotion gate — what counts as evidence

Last updated: 2026-08-28

## The rule

**Only matched margin against the frozen champion pool counts.**

A candidate may enter `main.py` only when, against `frozen_notebook_v16_premium_market`
and `frozen_notebook_v17_market_storage` on unseen seeds, both seats:

1. zero agent-error turns;
2. non-inferior mean score difference;
3. non-inferior P10 and worst-20% score difference;
4. no capital-collapse episode (score < 1000);
5. an explained execution profile.

## What is NOT evidence

Results against the locally authored opponent pool (`local_*`, `modern_*`,
BUILT_IN `pass`/`random`/`starter`) do not constitute promotion evidence.
These opponents share correlated blind spots with our own codebase — the
K009 "98.1% non-loss" figure was measured on this pool and says nothing
about champion competitiveness (the same agent scores ~24k vs ~150k against
the frozen champions). Local-pool runs are valid only as:

- legality / crash smoke tests;
- regression detectors for execution-layer changes;
- cheap iteration signal during development.

## Canonical measurement

```powershell
.\.venv\Scripts\python.exe scripts\evaluate.py `
  --agent <candidate_entry.py> `
  --opponents frozen_notebook_v16_premium_market frozen_notebook_v17_market_storage `
  --seeds <N>=5 --start-seed <unseen> `
  --output reports\<name>.json
```

Both seats are always run. Promotion requires the gate on seeds the
candidate was not tuned on.
