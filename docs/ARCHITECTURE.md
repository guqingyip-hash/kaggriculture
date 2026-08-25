# Architecture

## Dependency direction

The production code follows inward dependencies toward stable data and pure
queries:

`models -> board -> {economics, planning, routing, tasks} -> controller`

`economy_model -> strategy -> optimization -> main`

`state`, `memory`, `telemetry`, and `validation` are boundary services.

`quadrants` and `economy_model` are pure experimental services. Their policy
switches default off until matched validation earns promotion.

Higher layers may import lower layers. Lower layers must not import controllers,
experiment wrappers, evaluation scripts, or the submission entry point.

## Modules

### farm_agent.models

Owns stable value objects and named policies:

- CropPlan: one crop's plot count, price, harvest age, and planting cutoff;
- FarmPolicy: crop, worker, selling, fertilizer, and animal controls;
- UnitPlan: an action and the target/crop reservations it creates;
- named immutable baseline policies.

New policy parameters belong here only when they represent configuration rather
than transient game state.

### farm_agent.board

Contains pure board queries and geometry. Functions in this module do not make
strategic decisions and do not mutate observations.

New structures such as animals, weeds, coops, and pastures should first receive
query helpers here.

### farm_agent.planning

Contains decisions:

- one-unit task planning;
- multi-unit target reservation and shared-resource accounting through one
  SchedulingLedger.

Future task types should produce UnitPlan objects. This keeps reservations
explicit and avoids positional tuples with undocumented meanings.

### farm_agent.tasks

Owns persistent task identity, deadlines, value estimates, path costs, and
cross-hour unit assignments. It is an opt-in execution operator because global
greedy assignment is not universally profitable.

### farm_agent.economics

Owns the shared cash budget and ordered market queue: hiring, selling, animal
and fertilizer purchasing, and seed purchasing. Unit planning does not spend
money or emit market orders.

### farm_agent.economy_model

Contains side-effect-free crop-margin and land-return estimates. It may use
public prices and public opponent crop counts, but never private opponent state.

### farm_agent.strategy and farm_agent.optimization

`strategy` generates and scores daily candidate plans without mutating the
environment. `optimization` retains one selected plan for the day and invokes
the normal controller. Future learned rankers may replace or blend the scoring
function, but must not bypass action validation.

### farm_agent.telemetry, farm_agent.effect_audit, farm_agent.dataset

These modules form the measurement boundary: compact JSON-safe state features,
requested-action versus observed-effect attribution, and leakage-resistant
decision records. They do not decide competition actions.

### farm_agent.quadrants

Contains quadrant geometry, workload estimates, and optional worker affinity.
Affinity is a soft routing preference behind a policy flag; the global
scheduler remains the promoted default after the first matched experiment.

### farm_agent.state

AgentState.from_observation() is the only typed adapter for the environment's
loose dictionary schema. Environment-key parsing belongs here.

### farm_agent.routing

Turns a task target into the next legal shortest-path movement action. Task
selection must not encode its own movement policy.

### farm_agent.validation

Normalizes the final submission against the official unit and market action
contract. Invalid unit actions degrade to PASS; malformed market orders are
removed before submission.

### farm_agent.memory

Maintains per-player, per-episode telemetry in process. It has no filesystem,
network, or console side effects and resets when a new episode starts.

### farm_agent.controller

The controller is intentionally thin: parse state, update memory, invoke unit
and economic planners, validate the proposed submission, and record actions.

### main.py

The stable entry point. It selects the promoted optimizer, exposes agent(obs), and
re-exports the old public names so evaluation and experiment wrappers remain
compatible.

It should not accumulate new strategy logic.

## Extension rules

1. Add observation fields to AgentState.
2. Add pure board queries for new tile or structure types.
3. Represent new planned work explicitly instead of encoding meaning in list
   positions or magic strings.
4. Add the component to the scheduler/controller.
5. Test the component alone, then test the complete action contract.
6. Compare new behavior against a frozen baseline before promotion.

## Deployment note

The maintainable source is now multi-file. Local evaluation must run from the
project root so main.py can import farm_agent. Before a competition upload,
run `scripts/build_submission.py`. It creates a deterministic archive, embeds a
hash manifest, verifies every member, and executes the extracted archive in an
isolated directory. Do not manually assemble an upload.
