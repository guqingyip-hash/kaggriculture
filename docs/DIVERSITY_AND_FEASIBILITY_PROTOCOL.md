# Population Diversity and Static Feasibility Protocol

This protocol audits an EA population before a costly rollout. It is not a fitness function and it does not remove candidates.

## Diversity

`farm_agent.policy_diversity` reports exact repaired-genome duplicates, normalized field entropy, sampled mixed-field distances, and a compiled-route signature. The route signature is only a deterministic macro-route proxy; true behavioural diversity requires matched replay traces.

## Feasibility

`farm_agent.route_feasibility` separates two evidence classes:

- **Structural flags:** the configured animal purchase window cannot physically meet a species target under that species' own daily cap. A late crop-stop date is only a pressure signal because the crop can be planted earlier.
- **Pressure flags:** workload, staged animal capital, staged land capital, and late feed-dependent purchases. These are soft because early crop income, prices, Town demand, and task execution are dynamic.

In particular, a route whose nominal capital commitments exceed $3,000 must not be rejected: it may intentionally finance later investment from early cash flow.

Run:

```powershell
.\.venv\Scripts\python.exe scripts\audit_v4_population.py runs\compiled_own_score\v4_eto_population_47000.json --output reports\v4_population_audit_47000.json
```

The command is read-only with respect to the population and safe while a collector evaluates it.
