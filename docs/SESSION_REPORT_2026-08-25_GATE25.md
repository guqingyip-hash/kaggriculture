# Session Report - 2026-08-25 - Gate 2.5 selector attribution and corpus runner

Author: Codex  
Status: analysis tooling accepted; no production policy promotion.

## Objective

Explain the observed gap between the current daily analytical selector and the
fixed `baseline_v5` candidate, then make the next counterfactual corpus
collection restartable and auditable.

## Changes

- `scripts/analyze_selector_loss.py`: analysis-only, one record per decision
  point. It compares the `total_score` selected plan to `baseline_v5`, reports
  selector loss, oracle regret, and groups by day, opponent, seat, partition,
  and selected plan.
- `tests/test_selector_loss_analysis.py`: verifies that attribution counts
  decision points, not candidate rows, and that loss signs are correct.
- `scripts/collect_counterfactual_corpus.py`: sharded, resumable corpus
  collector. Every `(opponent, seed, seat)` result is atomically written as a
  shard; `--resume` skips completed shards. It merges only when all requested
  shards succeed. `--workers 1` is a first-class sequential mode; if Windows
  multiprocessing pipes are denied, parallel collection automatically falls
  back to it.

No submission action, candidate-policy, or `main.py` code was changed.

## Existing 504-row diagnostic result

Input: `runs/datasets/counterfactual_gate3_25100.jsonl`  
Output: `reports/gate25_selector_loss_25100.json`

The dataset has 72 decision points (3 opponents x 2 seeds x 2 seats x 6 days)
and seven candidate plans per point. Under commit-plan semantics:

| Finding | Value | Interpretation |
| --- | ---: | --- |
| Selector worse than baseline | 42 / 72 points | Signal worth retesting on more independent contexts. |
| Mean loss relative to baseline | 1,272.46 | The existing selector is not a safe default in this small corpus. |
| `capital_conservative` selections | 40 points | It is selected excessively by `total_score`. |
| `capital_conservative` loss rate | 92.5% | It is the first candidate family to audit. |
| Mean loss when `capital_conservative` selected | 4,418.73 | High-priority hypothesis, not a promotion decision. |
| Day 5 mean loss | 4,560.17 | Early/mid-game selection requires scrutiny. |
| Day 10 mean loss | 7,158.33 | Largest observed day-level loss. |
| Day 15 mean loss | -6,338.75 | The selector is useful in this observed phase. |

The largest events usually selected `capital_conservative` even when
`baseline_v5`, `market_scarcity`, or `town_demand` had higher counterfactual
returns. This suggests that the analytical score over-rewards cash preservation
or under-prices long-horizon asset continuity. It does **not** yet prove that
the candidate should be removed: the corpus is small, labels are commit-plan
returns, and the modern local opponents may share blind spots.

## Smoke verification

Command:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_selector_loss_analysis -v
.\.venv\Scripts\python.exe scripts\collect_counterfactual_corpus.py `
  --opponents modern_global_v5 --seeds 1 --start-seed 25300 `
  --decision-days 0 --episode-steps 48 --workers 1 `
  --output-dir runs\datasets\gate25_smoke
.\.venv\Scripts\python.exe scripts\analyze_selector_loss.py `
  runs\datasets\gate25_smoke\counterfactual_corpus.jsonl `
  --output reports\gate25_smoke_loss.json
```

Result: two seat shards, 14 candidate rows, merged dataset and report created.
The smoke is a plumbing check only; 48 steps cannot evaluate seasonal strategy.

Full suite after the changes: **124 / 124 tests passed**.

## Runtime limitation

The controlled execution environment denied Windows multiprocessing pipes
(`PermissionError: WinError 5`) and later reclaimed background child processes.
No full corpus shard was produced here. This is an execution-host limitation,
not evidence that the collector is invalid. The collector therefore preserves a
tested sequential/resume path for local use.

## Recommended next run (local machine)

Run this first as one visible local terminal process, not as an unverified
background swarm:

```powershell
.\.venv\Scripts\python.exe scripts\collect_counterfactual_corpus.py `
  --opponents local_high_value local_melon_sheep local_supply_pressure local_scarcity modern_hold_release modern_global_v5 modern_town_demand modern_market_scarcity `
  --seeds 4 --start-seed 25200 --decision-days 0,8,16,23 `
  --episode-steps 720 --workers 1 `
  --output-dir runs\datasets\gate25_corpus_25200 --resume
```

Expected: 8 opponents x 4 seeds x 2 seats x 4 days x 7 candidates = 1,792
new rows. Combined with the existing 504-row Gate 3 batch, this yields 2,296
candidate rows before any additional collection. On interruption, run the same
command with `--resume`; complete shard files are retained.

When it finishes:

```powershell
.\.venv\Scripts\python.exe scripts\analyze_selector_loss.py `
  runs\datasets\gate25_corpus_25200\counterfactual_corpus.jsonl `
  --output reports\gate25_selector_loss_25200.json
```

Do not train or integrate a new MLP until this report is examined and the
combined corpus has enough independent seed/opponent/Town groups.

## Controlled selector ablation — K010 (2026-08-26)

The 1,792-row corpus strengthened the original warning about the selector:
under **commit-plan counterfactual labels**, `capital_conservative` was chosen
145 / 256 times and those choices had mean loss `+3,881.63` versus retaining
`baseline_v5`. This was treated as a hypothesis about the selector, not proof
that the policy itself should be removed.

Two deliberately narrow wrappers were evaluated without changing `main.py`:

| Variant | Candidate availability | Modern-pool result (9 opponents × 2 seeds × 2 seats = 36 games) | Decision |
| --- | --- | ---: | --- |
| `K009_OPTIMIZATION_V5` | Existing behavior | 33 W / 1 L / 2 T; mean score 34,518.08 | Current control. |
| `K010_NO_CAPITAL_CONSERVATIVE` | Never offer the conservative candidate | 18 W / 18 L / 0 T; mean score 23,053.53 | Reject. |
| `K010_EARLY_CAPITAL_CONSERVATIVE_ONLY` | Offer it only on day 0 | 10 W / 22 L / 4 T; mean score 10,220.22 | Reject. |

Commands used (identical seeds and seats for all three):

```powershell
.\.venv\Scripts\python.exe scripts\evaluate.py --agent main.py --modern-pool `
  --seeds 2 --start-seed 25400 --output reports\k010_baseline_v5_25400.json
.\.venv\Scripts\python.exe scripts\evaluate.py `
  --agent experiment_agents\candidate_no_conservative.py --modern-pool `
  --seeds 2 --start-seed 25400 --output reports\k010_no_conservative_25400.json
.\.venv\Scripts\python.exe scripts\evaluate.py `
  --agent experiment_agents\candidate_early_conservative.py --modern-pool `
  --seeds 2 --start-seed 25400 --output reports\k010_early_conservative_25400.json
```

### What this falsified

The apparent selector defect is **not** fixed by removing the candidate or by
withholding it after day 0. The conservative policy creates a viable
cash/labour/seed trajectory that is needed beyond its apparent selection day.
When it disappears from the candidate set, the selected macro policy can change
but the prior operational trajectory cannot be repaired; the day-0-only variant
also repeatedly collapsed to the 1,200 starting-floor outcome.

The next intervention must therefore preserve a viable opening while changing
the *switching semantics*: retain the candidate library, introduce state-aware
exit conditions or a bounded daily replan, and evaluate that mechanism against
the same frozen pool. Do **not** promote either K010 ablation or upload it.

Verification after implementation: **126 / 126 tests passed**.

## Gate 2.6 — intervention-consistent labels (2026-08-26)

The K010 failure exposed a label/action mismatch. The original corpus asks:

```text
What if candidate P controlled every remaining hour until terminal?
```

The deployed agent instead asks once per day:

```text
What if candidate P controls today, then tomorrow's selector can replan?
```

`farm_agent/counterfactual.py` now supports `intervention_steps`. For a
non-null horizon it runs the candidate until `start_step + horizon`, then
returns control to the promoted selector while preserving episode memory. The
collector and one-off generator expose this with `--intervention-steps` and
write a distinct semantic label such as
`intervene_24_steps_then_replan`. Existing commit-label data and behavior are
unchanged when the option is omitted.

Smoke command (completed successfully; 14 rows across two seats):

```powershell
.\.venv\Scripts\python.exe scripts\generate_counterfactual_dataset.py `
  --opponents modern_global_v5 --seeds 1 --start-seed 25500 `
  --decision-days 0 --episode-steps 48 --intervention-steps 24 `
  --output runs\datasets\gate26_daily_smoke.jsonl
```

The next meaningful corpus is a small but full-length daily-intervention batch
(for example: 8 opponents × 2 seeds × 2 seats × days 0, 8, 16, 23 × 7 plans =
896 rows). It should be analyzed separately from commit labels; they answer
different questions and must not be silently pooled for MLP training.

Full regression after this change: **127 / 127 tests passed**.
