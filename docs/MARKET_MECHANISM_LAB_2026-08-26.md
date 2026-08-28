# Market Mechanism Lab — 2026-08-26

## Question

Does a visible, concentrated opponent sale causally hurt the promoted focal
farm through the shared public market, and does the magnitude/timing matter?

This is a mechanism experiment. It does not promote a new submission policy.

## Design

The focal side is always `ECONOMIC_V5`. The opponent is always the same
`HOLD_POLICY`: identical crop, labour, land, and routing rules to V5, but with
a deliberately high sell threshold so premium products accumulate in its shed.

The only treatment is one market action at hour 0 on a specified day:

```text
control_hold       opponent keeps holding
release_day_12     opponent tries to sell held MELON / TOMATO / STRAWBERRY
release_day_18     same intervention later
release_day_24     same intervention later
```

Each condition uses the same three environment seeds (`26000..26002`) and both
seats. Thus each condition has six matched games. The report records all daily
public market states, a three-day hourly window around each intervention, and
the submitted day-0 market orders.

This is a useful control because the opponent's farm is not swapped for a
completely different policy: its economic route is held fixed, and we alter
only its release action. It still does not fully isolate the treatment from
the opponent's own cash change—that cash change is part of the actual economic
mechanism of a sale.

## First completed panel

Command:

```powershell
.\.venv\Scripts\python.exe scripts\market_mechanism_lab.py `
  --seeds 3 --start-seed 26000 `
  --output runs\mechanisms\market_lab_26000_3.json
```

| Regime | Games | Focal mean final coins | Delta vs hold control |
| --- | ---: | ---: | ---: |
| `control_hold` | 6 | 33,616.67 | 0.00 |
| `release_day_12` | 6 | 33,616.67 | 0.00 |
| `release_day_18` | 6 | 29,467.50 | -4,149.17 |
| `release_day_24` | 6 | 29,437.83 | -4,178.83 |

### Direct trace evidence

At day 12 the opponent had no premium inventory to release; its submitted
release order was empty. This is an **ineffective treatment**, not evidence
that day 12 is market-safe.

At day 18 every seed/seat released 30 MELON. From hour 0 to hour 1:

```text
MELON inventory: about +29 units
MELON price:     about -16 coins immediately
```

The day-24 release produced roughly the same final-score harm despite a
slightly smaller immediate price drop in this small panel. The current agent
therefore needs a public opponent-supply feature and an action rule for
anticipated glut; it should not blindly depend on base-price crop ranking.

## Dose-response follow-up

Same day 18, same seeds, same seats, only release quantity changed:

| Maximum MELON release | Focal mean final coins | Delta vs matched control |
| --- | ---: | ---: |
| 5 | 33,075.67 | -541.00 |
| 15 | 31,783.67 | -1,833.00 |
| 30 (all held in these runs) | 29,467.50 | -4,149.17 |

Commands:

```powershell
.\.venv\Scripts\python.exe scripts\market_mechanism_lab.py `
  --seeds 3 --start-seed 26000 --shock-days 18 `
  --max-release-per-product 5 `
  --output runs\mechanisms\market_lab_day18_cap5_26000_3.json

.\.venv\Scripts\python.exe scripts\market_mechanism_lab.py `
  --seeds 3 --start-seed 26000 --shock-days 18 `
  --max-release-per-product 15 `
  --output runs\mechanisms\market_lab_day18_cap15_26000_3.json
```

The pattern is monotone and strongly supports real market sensitivity. It is
not sufficient to fit a precise curve: six games per point and a single
product-dominant route leave substantial uncertainty.

## What we can responsibly use now

- A large, public MELON release around day 18–24 is a real danger signal.
- The visible opponent board/shed proxy should contribute to a **glut-risk
  score**, not cause an unconditional strategy switch.
- Market-aware policy changes should be tested first as a narrow sell/hold or
  crop-diversification overlay, not as a replacement for the working V5 route.

## Next controlled panels

Run them in this order. Each answers a different question, so do not pool
their rows as though they were one training distribution.

1. **Buy shock / scarcity:** same hold-release design, but purchase WHEAT or
   FERTILIZER at fixed quantities. Measure price lift and recovery.
2. **Product-specific response:** repeat the day-18 5/15/all dose curve for
   TOMATO and STRAWBERRY. Their official price curves are different.
3. **Recovery horizon:** retain day-18 MELON shock, report prices/inventory at
   1, 4, 12, 24, and 48 hours after release, stratified by Town shops.
4. **Opponent observability:** compare the actual visible crop-count proxy
   against the measured future price impact. This tests whether the agent can
   detect the shock early enough to act.

Promotion gate: add a production market overlay only if it improves matched
modern-pool wins and lower-tail scores on held-out seeds/opponents, while
retaining zero action errors. A market mechanism report alone is never a
promotion result.
