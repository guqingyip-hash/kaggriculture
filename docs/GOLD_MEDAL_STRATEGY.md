# Gold-medal strategy and multi-agent research roadmap

Last updated: 2026-08-25

## Objective

There are two related but different targets:

- Kaggle competition gold: approximately the top 10 plus 0.2% of teams under
  the general Kaggle competition-medal formula. The exact cutoff changes with
  participation.
- Kaggriculture cash prize: top 10. The official prize page currently assigns
  USD 5000 to each of places 1 through 10.

Official references:

- https://www.kaggle.com/competitions/kaggriculture/overview/prizes
- https://www.kaggle.com/progression/competitions
- https://www.kaggle.com/competitions/kaggriculture/overview/citation

The competition rating is based on win, loss, or tie, not final coin margin.
The final ranking uses accumulated episodes and a Bradley-Terry tournament.
Therefore the correct objective is robust win probability, not maximum coins
in a favorable single episode.

## Current honest assessment

The project is a sound engineering baseline but is not yet a gold contender.

- Engineering and legality: strong foundation.
- Economic understanding: early to intermediate.
- Opponent modeling: early.
- Long-horizon planning: early.
- Learned value/ranking: not yet established.
- Generalization to hidden strong opponents: unknown.

Estimated gold-readiness is 15% to 25%. This is an internal engineering
judgment, not an official probability or course-progress measure.

## Internal gold-readiness gates

These are research targets, not Kaggle rules:

- 20 to 50 strategically distinct frozen opponents;
- at least 50 independent seeds and both seats;
- at least 2000 final offline validation games;
- zero errors, invalid turns, and timeouts;
- greater than 65% aggregate win rate against a peer-strength pool;
- no major opponent family below approximately 50% to 55% win rate;
- no collapse in P10 or worst-20% performance;
- positive paired confidence interval against the frozen champion;
- leave-one-opponent-family-out robustness;
- two complementary final active submissions rather than parameter clones.

Meeting these gates does not guarantee gold. Failing them is evidence that a
top-10 or top-gold result would depend heavily on leaderboard luck.

## Main innovation thesis

The recommended research direction is:

> Opponent-aware, risk-sensitive, population-based model predictive
> optimization.

The agent should:

1. infer a probability distribution over opponent strategies;
2. forecast opponent production and market impact;
3. generate diverse legal macro plans;
4. evaluate plans with a fast economic simulator or cloned-state rollout;
5. use a learned model to estimate residual value or win probability;
6. optimize expected win probability and downside risk;
7. execute through the existing legal task scheduler;
8. update its opponent belief from observed outcomes.

This direction connects evolutionary computation, optimization agents,
opponent modeling, model-based planning, PyTorch, and multi-agent learning.

## Promising innovations

### Opponent belief model

Maintain probabilities over opponent archetypes instead of making a single
hard classification. Update beliefs from public money, crops, structures,
animals, land, hands, positions, and market changes.

### Market-impact forecasting

Estimate future harvest windows and likely sales from visible opponent assets.
Predict price crashes or scarcity before they occur. This matters because the
official market processes simultaneous orders unit by unit, and premium goods
can crash rapidly under excess supply.

### Real or approximate rollouts

First test whether the environment can be cloned at a daily decision point. If
not, build a fast macro simulator for cash, crops, labour, animals, land, Town,
market inventory, and opponent supply. Movement details can remain in the rule
executor.

### Win-probability and risk objective

When leading, prefer low-risk plans that preserve the win. When behind, allow
higher-variance recovery plans. Candidate ranking should estimate:

```text
expected win probability
- risk_weight * downside risk
- uncertainty_weight * model uncertainty
```

### Competitive coevolution

Maintain historical champions and evolve exploiters specifically against their
weaknesses. Add successful exploiters to the opponent league, then train the
next robust challenger against the expanded league.

### Analytical and learned fusion

Do not replace legality and economics with a black box. Blend analytical
return, learned value, predicted win probability, opponent risk, and
uncertainty. EA can optimize the feature mask and fusion/risk coefficients.

## What is not sufficient innovation

- adding PyTorch without defensible labels;
- using an RNN or GRU without sequence ablation;
- evolving a large neural network before obtaining enough grouped data;
- forcing every worker to move when no profitable task exists;
- maximizing one-game coin records;
- validating only against opponents written from the same codebase;
- changing many components at once without ablation.

## What multi-agent means in this project

The term has four distinct levels. They must not be confused.

### Level 1: farmer and hands as cooperative agents

The environment has one submitted controller, but it controls a farmer and
multiple hands simultaneously. They can be modeled as cooperative agents with:

- individual position and inventory;
- individual legal action;
- shared farm money, seeds, shed, crops, and goals;
- competition for tasks and shared resources.

The recommended architecture is centralized planning with decentralized
execution:

```text
global farm state
  -> shared task board
  -> each unit bids for tasks
  -> global assignment resolves conflicts
  -> each unit executes one local action
```

A useful bid is:

```text
task value
+ deadline urgency
+ assignment continuity
- path cost
- resource conflict risk
```

This extends the current persistent task queue. It does not require an LLM or
a separately trained model for every hand.

### Level 2: strategic experts inside one submitted bot

One submission can contain several proposal-producing experts:

- crop portfolio expert;
- labour and land expert;
- animal-chain expert;
- market-timing expert;
- Town-demand expert;
- opponent-model expert;
- risk-control expert.

Each expert returns a structured proposal:

```text
name
candidate plan
expected return
predicted win probability
risk
confidence
resource requirements
explanation
```

A coordinator compares compatible proposals, builds complete plans, performs
rollouts, and selects one. These are software agents or experts inside one
competition agent, not independent Kaggle submissions.

### Level 3: population and league agents during training

Maintain many independent policies:

- historical champions;
- economy specialists;
- Town specialists;
- market dumpers;
- scarcity exploiters;
- animal specialists;
- conservative controls;
- aggressive expanders;
- adversarial exploiters.

Run a payoff matrix across this population. Use competitive coevolution,
MAP-Elites, league training, or population-based training to create new
challengers and expose cyclic weaknesses.

This is the most important multi-agent level for hidden-opponent robustness.

### Level 4: two active Kaggle submissions

Kaggle currently keeps only the latest two submissions active for final
evaluation. Treat them as a portfolio:

- Agent A: robust, conservative, low-tail-risk control;
- Agent B: adaptive, opponent-aware, higher-upside challenger.

Do not use two nearly identical parameter variants. Their failure modes should
be meaningfully different.

## Proposed multi-agent implementation sequence

### MA-1: proposal protocol

Create an immutable `AgentProposal`/ `PlanProposal` schema shared by all
strategic experts. No expert writes actions directly.

### MA-2: expert ensemble

Wrap the existing seven candidate-plan families as independent experts. Add a
coordinator that logs every proposal, score, risk, confidence, and selection.

### MA-3: unit auction

Replace fixed global greedy assignment with a tested auction or matching layer.
Compare greedy, auction, and Hungarian/min-cost assignment on identical states.

### MA-4: opponent belief

Implement a probability distribution over opponent archetypes and update it
from public observations. Feed the belief into candidate generation and
rollouts.

### MA-5: league and payoff matrix

Freeze every promoted champion and every successful exploiter. Track pairwise
win rates, both seats, uncertainty, and cyclic dominance.

### MA-6: coevolution

Use EA to generate challengers against sampled league mixtures and to generate
exploiters against the current champion. Promote only candidates that improve
robust league performance, not one matchup.

### MA-7: learned coordinator

After solving label semantics, train a small value or pairwise-ranking model to
rerank structured proposals. Preserve analytical and rule-based fallback.

## Research contribution that could be publishable

A credible project contribution would be:

> A hierarchical evolutionary optimization agent that combines opponent
> belief, market-impact model predictive control, cooperative unit-task
> allocation, and competitive coevolution under a risk-sensitive win
> objective.

The scientific value would come from ablations:

- no opponent belief versus belief;
- analytical rollout versus learned residual;
- greedy versus auction task assignment;
- fixed opponent pool versus coevolution;
- expected coins versus win-probability/CVaR objective;
- one policy versus a diverse league.

Novel terminology alone is not a contribution. The system must show robust
improvement on untouched opponent families, seeds, seats, and Town states.
