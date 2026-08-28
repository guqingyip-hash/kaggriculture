# Research backlog: economy, replay meta, and robust strategy discovery

Last updated: 2026-08-25  
Status: research plan; no production policy change is authorized by this file.

## Purpose

This document records the evidence-led work that should precede major model
complexity. The current agent must first establish why it wins or loses in
economic and operational terms before it trains a learned ranker, applies EA,
or claims an ETO benefit.

The immediate objective is to turn these unknowns into measured quantities:

```text
What produces score and margin?
What destroys score (idle work, travel, shed loss, crop decay, price glut)?
Which public opponent and Town contexts change the best route?
Which improvements generalize beyond one local seed or opponent?
```

## Guardrails

1. The installed Kaggriculture source and automated tests remain the source of
   truth. Web notes may be stale or incorrect.
2. No public replay, Notebook, or agent source is copied into the submitted
   policy without license/provenance review and an independent test.
3. Replay-tape reproduction is an open-loop diagnostic, not proof of live
   leaderboard strength. It must be separated from closed-loop evaluation.
4. Every strategy hypothesis needs a controlled experiment, a seed/opponent
   manifest, and an explicit promotion threshold.
5. Do not tune to the same groups used to judge a result. Keep grouped,
   untouched seed/opponent/Town tests.
6. This backlog does not authorize changes to `main.py`, the promoted V5,
   dependency installation, commits, pushes, or Kaggle submissions.

## Confirmed environment facts to audit locally

The following are documented by the official environment and must be pinned
against the installed `kaggle-environments==1.32.7` implementation before
they are used in policy logic.

| Mechanism | Strategic consequence | Required local test / diagnostic |
| --- | --- | --- |
| Season is 30 days x 24 turns = 720 turns | A plan must include a latest viable planting, harvesting, transport, and selling time. | Per-crop endgame feasibility table. |
| Four 5x5 quadrants; only NW starts open; land costs rise. | Expansion is an investment with route and labor cost, not a free capacity increase. | Marginal land-return experiment by day and worker count. |
| One farmer plus daily hired hands, one unit action per turn. | Action-hours and path lengths are scarce resources. | Action taxonomy and effective-work-rate trace. |
| Plants require daily watering; animals require daily feed. | A missed service can create irreversible loss. | Deadline-miss and repair trace. |
| Shed capacity is 100 non-seed items; overflow is destroyed. | Stockpiling and harvesting without a sale/transport plan can lose real value. | Overflow counter and value-lost estimate. |
| End-of-season unsold inventory has no bank value. | Liquidation must be a planned phase. | Terminal inventory and unrealized-value report. |
| At most 10 market orders per turn; extras are silently dropped. | Market queues require validation and order-level telemetry. | Requested-versus-committed market-order audit. |
| Sale prices are dynamic and product-specific; premium goods can be glut-sensitive. | Gross yield is not realized profit; opponent production and sell timing matter. | Price/inventory/sale trace by product. |
| Town demand changes the public market over time. | Town state should appear in candidate-plan features and route selection. | Town-regime stratified evaluation. |

Primary references:

- Official environment README: <https://github.com/Kaggle/kaggle-environments/blob/master/kaggle_environments/envs/kaggriculture/README.md>
- Official Kaggriculture agent guide: <https://github.com/Kaggle/kaggle-environments/blob/master/kaggle_environments/envs/kaggriculture/AGENTS.md>
- Installed source is authoritative when these disagree.

## Research hypotheses

These are hypotheses, not established facts. They are ordered by expected
value of information.

| ID | Hypothesis | Minimal discriminating experiment | Evidence needed to act |
| --- | --- | --- | --- |
| H1 | Current score loss is dominated by ineffective unit-hours and routing, not a single crop choice. | Trace all unit actions for matched games and value-tag every action. | Effective work rate and travel share correlate with reward/margin across seeds. |
| H2 | The agent loses material value through shed overflow or terminal unsold inventory. | Add a no-policy-change accounting trace for deposits, overflows, shed stock, and terminal stock. | Measured loss is large enough to exceed the cost of a fix. |
| H3 | Day 20-30 capacity management is the main macro gap. | Compare daily farm mix, active tiles, worker-hours, sales, and cash curve to strong replay samples. | Late-game idle tiles / infeasible crops / unsold stock explain a repeatable gap. |
| H4 | A single route is exposed to public market gluts. | Run fixed macro routes against contrasting opponent production mixes and Town states. | Same route has significant downside under a recognizable public regime. |
| H5 | Land and hand purchases need profitability gates rather than unconditional triggers. | Sweep land/hire timing under fixed seeds and both seats, measuring marginal payoff and payback horizon. | A stable region dominates the current threshold on validation groups. |
| H6 | Animals / fertilizer can add value only under a service-capacity and market-margin condition. | Evaluate component addition/removal with workload, feed, care, collection, transport, and sale accounting. | Positive paired value after all opportunity costs, not only higher activity. |
| H7 | Visible opponent layout and public Town/shop state can choose between a small route library. | Build a shadow classifier over public features, then compare routes under matched contexts. | Route selection beats the best fixed route on held-out context groups. |

## P0-P7 execution order

### P0 - Economy cards and endgame feasibility

Create a pure, documented `economy_card` for every crop, animal, fertilizer,
land purchase, and hired hand. It must capture:

```text
cash cost; required actions; maturity/production timing; service deadlines;
expected yield; transport/shed requirements; market sensitivity; Town demand;
latest feasible day; conservative and optimistic margin.
```

Deliverable: a Markdown table plus a pure calculation/test module. It does not
modify the promoted policy.

Promotion criterion: calculations match pinned local-environment probes.

### P1 - Own-agent action and value trace

Create an analysis-only trace for a full local game. Every unit-hour should be
classified as one of:

```text
move_to_value, service_water, plant, harvest, pickup_drop, weed_repair,
animal_service, build, market_enabling, unavoidable_wait, avoidable_idle,
invalid_or_no_effect.
```

Also record action requested, action observed, target, path length, deadline,
and a conservative value attribution where possible.

Deliverable: per-day summary and full JSONL trace under ignored `runs/`.

Promotion criterion: traces are generated without changing final actions and
identify every PASS as unavoidable or avoidable.

### P2 - Asset, inventory, and endgame audit

For each day, report:

```text
cash; market prices; inventory/shed load; overflow; seeds; crop/animal count;
unlocked tiles; active/idle/weed tiles; hands; sales; purchases; terminal
inventory; projected remaining feasible production.
```

Focus analysis on days 20-30. A tile whose expected cash cannot be realized
before step 719 is not productive capacity.

Deliverable: daily CSV/JSON and a compact terminal-loss report.

Promotion criterion: endgame losses can be assigned to specific mechanisms,
not described only as "the score is low".

### P3 - Market and Town mechanism probes

Use the environment to measure, not infer:

```text
price response to unit sales and purchases;
simultaneous/ordered market action effects;
Town consumption timing and product demand;
price recovery after a glut;
shed/market order edge cases.
```

Deliverable: one reproducible probe per mechanism and a `market_trace` report.

Promotion criterion: any market feature used by strategy has a matching probe
and uses only legal public observation fields.

### P4 - Replay and public-source intelligence

When Kaggle access is available, prefer a small, curated sample before bulk
download:

```text
1 own online replay;
3-5 high-score episodes;
3-5 public Notebooks / public agents;
then a daily high-Elo archive if access and competition rules permit.
```

Keep raw files local and ignored. Build a manifest:

```text
source URL; capture date; author/team; license; episode/submission ID;
seat; opponent; score; source hash; strategy family; notes.
```

Classify examples rather than copying them:

```text
stable staple route; high-growth expansion; animal chain; premium-crop route;
market-aware diversification; opponent-reactive route; replay tape.
```

Useful reference implementations and research methods:

- `lonespear/kaggriculture` demonstrates replay summaries, market traces,
  overflow checks, daily farm-mix reports, and pairwise tuning. Its performance
  claims are unverified for this repository; copy only the experimental ideas:
  <https://github.com/lonespear/kaggriculture>
- `COK-ZhangZiliang/Kaggriculture` illustrates a public-observation route
  selector with sticky decisions and replay/open-loop versus closed-loop
  distinction. It is a reference, not a drop-in dependency:
  <https://github.com/COK-ZhangZiliang/Kaggriculture>
- The working note below describes daily high-Elo episode archives and warns
  that they are selected examples rather than a ladder census. Verify dataset
  availability and competition rules before use:
  <https://pilkwangkim.github.io/posts/Kaggriculture-Working-Note-1-A-Farming-Economy-and-the-Replay-Meta/>
- Visual crop economics Notebook:
  <https://www.kaggle.com/code/georgymamarin/kaggriculture-visualized-what-every-crop-pays/output>

Promotion criterion: at least five strategy families are represented in a
provenance-tracked local research corpus. No source joins the submission by
default.

### P5 - Modern frozen pool and behavior clones

Convert verified route families into separate, maintainable local opponents:

```text
baseline; market pressure; rapid expansion; animal chain; premium-glut;
Town-aware; route-switching; anti-incumbent exploiter.
```

Distinguish four evaluation regimes:

```text
replay reproduction; open-loop replay diagnostic; closed-loop local match;
online Kaggle validation.
```

Deliverable: opponent manifest, fingerprints, provenance, and per-family
evaluation report. Preserve historical agents rather than silently replacing
them.

Promotion criterion: at least 20 strategically distinct opponents for final
league claims; start with smaller audited families.

### P6 - Candidate plan and route-selection experiments

Only after P0-P5 evidence exists, extend the legal candidate planner with
diverse macro plans and public-context conditions. Candidate plans must state:

```text
crop/animal mix; expansion/hiring budget; market/selling posture; endgame
liquidation rule; target labor load; route-switching compatibility conditions.
```

Use analytical economics and short rollout first. Compare fixed-route,
public-context route selection, and component overlays. Whole-policy switching
that strands existing assets is prohibited unless the accounting shows a net
benefit.

Promotion criterion: a named selector improves mean and downside metrics on
untouched grouped tests with zero legality/timing regression.

### P7 - Learning, EA, and ETO

This begins only after candidate-level counterfactual labels, non-neural
baselines, and the economic diagnostics are credible.

```text
learned ranker -> safe blend/fallback -> EA over interpretable configuration
-> equal-budget target-only EA vs ETO -> held-out league evaluation
```

Read `docs/GATE5_GATE6_KIMI_TASK.md` before work that reaches Gate 5 or Gate 6.

## What not to do yet

- Do not train a large RNN/GRU or evolve neural weights as a substitute for
  missing economics and labels.
- Do not optimize `non-PASS rate`; moving without value is not work.
- Do not use competitor identity, hidden opponent state, episode ID, or future
  replay actions as decision features.
- Do not promote a strategy because it wins a single replay, random opponent,
  or reused seed set.
- Do not make two leaderboard submissions parameter clones.

## Recommended next active task

Start P0 plus the smallest P1 instrumentation slice:

1. Re-read installed environment constants and write test-pinned economy cards
   for one crop, one animal, one land purchase, and one hired hand.
2. Add analysis-only accounting for terminal inventory and shed overflow.
3. Run a small both-seat matched sample against existing frozen opponents.
4. Report whether late-game idle capacity, inventory loss, travel, market
   mismatch, or service failures is currently the largest measured loss.

Do not change the promoted action policy in this task.
