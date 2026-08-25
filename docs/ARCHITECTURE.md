# Architecture

## Dependency direction

The production code follows one-way dependencies:

'models -> board -> planning -> controller -> main'

Higher layers may import lower layers. Lower layers must not import controllers,
experiment wrappers, evaluation scripts, or the submission entry point.

## Modules

### farm_agent.models

Owns stable value objects and named policies:

- CropPlan: one crop's plot count, price, harvest age, and planting cutoff;
- FarmPolicy: crop plans plus worker-hiring controls;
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
- multi-unit target reservation and shared-resource accounting;
- worker hiring;
- selling and seed purchasing.

Future task types should produce UnitPlan objects. This keeps reservations
explicit and avoids positional tuples with undocumented meanings.

### farm_agent.controller

AgentState.from_observation() is the boundary between the environment's loose
dictionary schema and internal typed data. The controller coordinates planning
and returns the Kaggle action contract.

Environment-key handling belongs here. Planning code should not repeatedly
parse raw observations.

### main.py

The stable entry point. It selects the default policy, exposes agent(obs), and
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
verify whether the submission accepts a package/zip. If it requires one Python
file, create and test a deterministic build step that bundles these modules;
do not manually copy code back into main.py.

