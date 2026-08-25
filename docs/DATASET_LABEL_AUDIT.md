# Dataset label-semantics audit (Gate 1)

Date: 2026-08-25
Auditor: Kimi
Scope: `scripts/generate_dataset.py` output (`runs/datasets/*.jsonl`),
`farm_agent/dataset.py`, `farm_agent/telemetry.py`, `farm_agent/strategy.py`,
`farm_agent/optimization.py`
Environment: `kaggle-environments==1.32.7`, verified against the frozen
baseline commit `d42c9a4`.

## 1. What one dataset row is

One row is written per episode-day at `hour == 0`, immediately before the
agent's first action of that day. A 30-day episode therefore produces up to 30
rows. The row mixes four field categories that must never be confused:

| Category | Fields | Meaning | Allowed use |
|---|---|---|---|
| Decision-time features | `state.*` | Public/private observation snapshot at the decision point | Model input |
| Candidate records | `candidates[]` | Every generated plan with heuristic scores | Model input (scores) |
| Behavior record | `selected_plan`, `action` | What the agent actually did | Behavior label / propensity |
| Post-episode outcome | `final_score`, `opponent_score`, `score_difference`, `outcome`, `return_from_state` | Terminal results, unknowable at decision time | Training label only |
| Episode metadata | `seed`, `seat`, `opponent`, `environment_version`, `final_town_signature`, `*_partition` | Grouping and provenance | Splitting / filtering only |

## 2. Field-by-field semantics

### 2.1 `state` (features)

Produced by `farm_agent/telemetry.py::observation_features`. Contains:

- `step`, `day`, `hour`, `player`: time and seat;
- `own`: money, hand count, hires today, unlocked quadrants, tile counts;
- `opponent`: the same public fields for the opponent farm;
- `market_prices`, `market_inventory`: current market state;
- `town_shops`: currently unlocked Town shops (decision-time value);
- `shed`, `seeds`: private inventory visible only to the owner.

Everything under `state` is observable at the decision point. The exact key
whitelist is pinned by `tests/test_dataset_labels.py`.

### 2.2 `candidates[]` (heuristic estimates, not ground truth)

Each entry serializes one `CandidatePlan`:

- `analytic_score`: heuristic projection over all remaining days
  (`strategy.py::score_policy` with full horizon);
- `rollout_score`: the **same heuristic** with `horizon_days=5`. Despite the
  name, this is not a simulated rollout — no environment stepping, no cloned
  state, no opponent simulation;
- `total_score`: `0.65 * analytic + 0.35 * rollout`;
- `policy`: the full generated policy dict;
- `reasons`: human-readable generation rationale.

These scores are deterministic functions of the state and policy. They are
legitimate model *inputs* (a learned ranker may use them as features), but
they are not outcome labels.

### 2.3 `selected_plan` and `action` (behavior)

`selected_plan` is the argmax-`total_score` plan name. Selection is sticky
within a day (`memory.strategic_plan_day`), and rows are only written at
hour 0 where fresh selection happens, so the row always records a fresh
selection.

**Semantic caveat — executed policy ≠ recorded candidate policy.**
`optimization.py::optimization_decision` executes
`replace(selected.policy, global_task_scheduling=True,
persistent_task_bonus=40.0)`. The `candidates[].policy` dict in the dataset is
the *generated* policy; the executed policy differs in those two fields. Any
analysis that reconstructs behavior from `candidates[].policy` must apply this
override.

`action` is the hour-0 submission (farmer action, hand actions, market
orders). The remaining 23 turns of the day are unrecorded execution detail.

### 2.4 Outcome fields (labels)

- `final_score`: own terminal money. Verified on the 540-row dataset: the
  day-29 row's `own.money` equals `final_score`, confirming the reward is
  terminal capital.
- `return_from_state`: `final_score - state.own.money` at the decision day.
  This is the realized Monte-Carlo return-to-go **of the behavior policy's
  selected plan only**. It conflates every later daily decision, execution
  quality, opponent behavior, and environment randomness. It is a valid value
  target for the selected plan under the behavior policy; it says nothing
  about unselected candidates.
- `outcome`, `score_difference`, `opponent_score`: terminal comparison
  quantities. Win/loss labels for win-probability models.

All 30 rows of one episode share the same terminal outcomes. Rows within an
episode are strongly correlated and must never be split across partitions or
treated as i.i.d. samples.

### 2.5 Episode metadata

- `seed`, `seat`, `opponent`: episode grouping keys;
- `environment_version`: guards against mixing pre/post balance-patch data;
- `final_town_signature`: signature of Town shops in the **final**
  observation, used only as a partitioning axis.

**Verified finding: Town shops change during an episode.** In all 18 episodes
of `k009_modern_full_24500.jsonl`, the set of unlocked shops at day 0 differs
from the final signature. Therefore:

- `state.town_shops` (decision-time) and `final_town_signature` (terminal)
  are different quantities;
- `final_town_signature` must never be used as a model feature — it is future
  information;
- partitioning on it is acceptable because it is an episode-level grouping
  key, not a feature.

### 2.6 Name collision

`state.opponent` (opponent farm snapshot dict) and row-level `opponent`
(opponent name string) share a name at different nesting levels. Not leakage,
but readers must distinguish them. Pinned by test comment.

## 3. What the current labels can and cannot support

Supported:

- value-to-go regression for the *selected* plan under the behavior policy
  (with the correlation caveat above);
- win/loss classification given state + selected plan;
- behavior cloning of `selected_plan` / `action`;
- ranking calibration of heuristic scores against realized return.

Not supported:

- candidate-level regret (which unselected plan was actually better);
- counterfactual plan comparison at a fixed decision point;
- off-policy evaluation of a different selection rule.

The preferred fix (cloning the environment at each decision point and
executing alternative candidate continuations under matched randomness) is
assessed in §4.

## 4. Environment clone/restore feasibility

**Verdict: counterfactual labels are achievable.** The kaggriculture
interpreter is fully stateless — all game state lives in
`env.steps[i][j].observation`, and its only RNG is re-derived each day from
`env.info["seed"]` (`kaggriculture.py:869–871`,
`rng = random.Random((seed * 1_000_003) ^ day)`). No numpy, no `os.urandom`,
no time-based seeds. Weed spawns (`kaggriculture.py:839`) and the daily Town
shop draw (`kaggriculture.py:891`) are the only RNG consumers.

Experimentally verified on the installed package (scratch probes under
`.tmp/probe_*.py`):

| Approach | Verdict |
|---|---|
| `copy.deepcopy(env)` mid-episode | Works; JSON-identical continuation |
| Replay from `seed` + recorded actions | Works bit-for-bit over 720 steps |
| Restore from `steps[:k+1]` + `info={"seed": ...}` | Works bit-for-bit, including from a saved replay JSON |
| `env.clone()` (framework method) | **Broken**: drops `info`, so the seed falls back to 0 and trajectories diverge; patching `clone.info["seed"]` fixes it |
| `env.toJSON()` | Includes `info.seed` and full `steps`; a saved replay is sufficient to reconstruct any decision point |

Seed resolution detail (`utils.py:199–232`): an unseeded episode draws a
random seed, scrubs it from configuration, and persists it in
`env.info["seed"]`, so even unseeded episodes are replayable from their
recorded `info`.

Recommended counterfactual pattern for Gate 2:

```python
seed = env.info["seed"]
k = day * 24                      # steps index of hour 0 on `day`
steps_json = json.loads(json.dumps(env.steps[:k + 1]))

def fork(actions_from_k_onward):
    e = make("kaggriculture",
             configuration={"episodeSteps": 720},
             info={"seed": seed},          # matched randomness
             steps=steps_json)
    for a in actions_from_k_onward:       # [action_p0, action_p1] per turn
        e.step(a)
    return e
```

For a live episode, `copy.deepcopy(env)` at the decision point is simpler and
equally exact.

**CRN caveat.** The per-day RNG stream is fixed by seed and day, but weed
spawning consumes one draw per *empty* tile. A branch that changes board
occupancy consumes a different number of draws, so later weed spawns and the
same-day shop draw are not structurally guaranteed to match across divergent
branches (they matched in the one-turn divergence probe, but that is not a
guarantee). Counterfactual comparisons should note this as a noise source.

**Observability note.** The recorded `env.steps` contain both players'
`private` state (opponent shed, seeds, inventories), even though agents only
see their own at runtime. For dataset generation, nothing about the opponent
is unrecoverable at restore time.

**Gate 2 consequence.** The preferred labeling strategy from the handoff is
available: at each hour-0 decision point, snapshot `env.info["seed"]` and the
step history, then roll every candidate continuation to episode end under
matched seeds. This yields candidate-level counterfactual returns — the exact
quantity the current dataset lacks.

## 5. Leakage guards added

`tests/test_dataset_labels.py` (5 tests, all passing):

1. `state` keys match an exact whitelist — new fields fail loudly;
2. no label or metadata field appears inside `state` (with the documented
   `opponent` collision excluded);
3. serialized candidates carry no outcome field — prevents copying episode
   reward onto unselected candidates;
4. partition assignment is deterministic for an episode group;
5. strict partition is the weakest-link combination of the three axes.

`tests/test_env_restore.py` (2 tests, all passing) pins the §4 capability:

1. restore from `steps[:k+1]` + `info={"seed"}` reproduces the recorded
   continuation bit-for-bit under matched actions;
2. the same holds after a `toJSON()` round trip, i.e. a saved replay file is
   sufficient to reconstruct a decision point.

If a `kaggle-environments` upgrade breaks either restore test, counterfactual
labeling must be re-audited before Gate 2 data collection.

## 6. Audit verdict

- Every existing training target now has a stated causal/predictive meaning;
  the central limitation (selected-plan-only labels, no counterfactuals) is
  confirmed and precisely characterized.
- No silent leakage path was found in the current generator; the two traps
  (`final_town_signature` as feature, reward duplication onto candidates) are
  now guarded by tests.
- Clone/restore is verified feasible (§4), so Gate 2 should use the
  preferred counterfactual labeling strategy: snapshot each hour-0 decision
  point and roll out every candidate under matched seeds. The CRN caveat
  (weed draws depend on board occupancy) must be recorded as a noise source
  in counterfactual comparisons.

Gate 1 is complete.
