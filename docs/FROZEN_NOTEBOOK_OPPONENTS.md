# Frozen Notebook Opponents

## Purpose

The imported notebooks are **evaluation opponents**, not code to merge into
the submitted `main.py`. They broaden the local pool with replay-derived,
route-conditioned policies that are materially different from this repository's
hand-authored policies.

Each notebook is stored unchanged in `frozen_sources/notebooks/`. The adapter
checks its SHA-256 before loading; a content change fails closed rather than
silently changing the opponent behind an old experiment name.

| Evaluation name | Vendored source | SHA-256 | Main observed mechanisms |
| --- | --- | --- | --- |
| `frozen_notebook_public_state` | `adaptive-public-state-multi-route.ipynb` | `b9dd4bf4d80c595c1114945f603fbf3301eacf328c9c8edf9080261a09674fcb` | Moon / Mutoy / Munib replay routes, public-state route gate, constrained market delta, late regime gate. |
| `frozen_notebook_shop_guard` | `adaptive-shop-guard.ipynb` | `4e80f17048c10dea359737ba28bec4f18405aa21cf19fa7dd1eb5a7430ce9ee8` | Shop-conditioned replay policy with execution guards, embedded in a Base85/zlib source blob. |
| `frozen_notebook_v16_premium_market` | `v111-8c4s-economic-core-premium-lead.ipynb` | `b2022324d441ef2c2dc7a7b8acd6b4790601e1b226def1996408c8d8fe4c7dc0` | Fixed 8 COW / 4 SHEEP high-throughput route with bounded one-turn premium-product market lead. |
| `frozen_notebook_v17_market_storage` | `v17-r1-rc2-high-score-10c-4s-market-storage.ipynb` | `ac60494c9f598623812dee3ba6548e377e2f603f8da1572192d0f4df84ad860e` | Three-quadrant 10 COW / 4 SHEEP route, storage and bounded market controls. |
| `frozen_notebook_v20_adaptive_multiroute` | `v20-adaptive-r1-multi-route-agent.ipynb` | `77e12be1d9632333975f4fb07a86a7561e5630b2cf87454af7c081d786033ea7` | Large packed adaptive multi-route policy; source is decoded in memory only. |
| `frozen_notebook_v21_route_portfolio` | `v21-r1-public-state-route-portfolio.ipynb` | `a6d1a9e10e40c86f2a1e4192f2d2d68d735f7d0c62351d57b1ef681e9ed414bd` | Packed public-state route portfolio with route selection and market-aware execution. |

Adapters:

- `experiment_agents/notebook_public_state_multi_route.py`
- `experiment_agents/notebook_adaptive_shop_guard.py`
- `experiment_agents/notebook_v16_premium_market.py`
- `experiment_agents/notebook_v17_market_storage.py`
- `experiment_agents/notebook_v20_adaptive_multiroute.py`
- `experiment_agents/notebook_v21_route_portfolio.py`
- shared loader: `experiment_agents/_notebook_freezer.py`

The adapters remove notebook-only file-writing / archive-building sections
before loading. They do not alter the embedded agent source, and are not part
of submission packaging.

## Initial contract smoke

Command:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate.py --agent main.py `
  --opponents frozen_notebook_public_state frozen_notebook_shop_guard `
  --seeds 1 --start-seed 26100 `
  --output reports\notebook_opponent_smoke_26100.json
```

Result: all four games reached `DONE`; no focal-agent error turns occurred.

| Opponent | Games | V5 focal mean coins | Mean coin difference |
| --- | ---: | ---: | ---: |
| `frozen_notebook_public_state` | 2 | 28,726 | -138,632 |
| `frozen_notebook_shop_guard` | 2 | 31,067 | -138,262 |

This establishes that the opponents are valid and extremely demanding on this
seed. It does **not** establish their true ranking or an exact weakness of V5:
one seed is only an interface/strength smoke test. The next valid comparison is
at least three new seeds, both seats, with per-day action and market traces.

## How to use them

They are included in `MODERN_OPPONENTS`, so the normal command now evaluates
against the expanded 15-opponent pool:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate.py --agent main.py `
  --modern-pool --seeds 3 --start-seed 26200 `
  --output reports\expanded_modern_pool_26200.json
```

Use their replays/trajectories as a source of hypotheses:

- extract an opening, a market-timing rule, or an observable route condition;
- reproduce it as a small local component or policy variant;
- run an ablation against both notebook opponents and the existing pool;
- retain it only if held-out, matched results improve.

Do not copy opaque payloads into `farm_agent`, train directly on final score
only, or treat one huge-score smoke as a guaranteed leaderboard policy.
