"""Small in-process episode memory with no filesystem side effects."""

from dataclasses import dataclass, field
from typing import Any

from .tasks import PersistentTaskQueue


@dataclass(frozen=True)
class OpponentSnapshot:
    money: float
    hands: int
    unlocked_land: int
    crops: dict[str, int]
    structures: dict[str, int]
    animals: dict[str, int]


@dataclass(frozen=True)
class OpponentChange:
    money_delta: float = 0.0
    hands_delta: int = 0
    unlocked_land_delta: int = 0
    crop_deltas: dict[str, int] = field(default_factory=dict)
    structure_deltas: dict[str, int] = field(default_factory=dict)
    animal_deltas: dict[str, int] = field(default_factory=dict)


def observe_opponent(obs: dict[str, Any]) -> OpponentSnapshot:
    """Summarize only the opponent state exposed by the official contract."""
    player = int(obs.get("player", 0))
    farms = obs.get("farms", [])
    opponent_index = 1 - player
    farm = farms[opponent_index] if len(farms) > opponent_index else {}
    crops: dict[str, int] = {}
    structures: dict[str, int] = {}
    animals: dict[str, int] = {}
    for row in farm.get("tiles", []):
        for tile in row:
            if not isinstance(tile, dict):
                continue
            kind = tile.get("kind")
            if kind == "PLANT":
                crop = str(tile.get("crop", "UNKNOWN"))
                crops[crop] = crops.get(crop, 0) + 1
            elif kind in {"COOP", "PASTURE"}:
                structures[kind] = structures.get(kind, 0) + 1
                animal = tile.get("animal")
                if animal:
                    animal = str(animal)
                    animals[animal] = animals.get(animal, 0) + 1
    return OpponentSnapshot(
        money=float(farm.get("money", 0.0)),
        hands=len(farm.get("hands", [])),
        unlocked_land=len(farm.get("unlocked_quadrants", [])),
        crops=crops,
        structures=structures,
        animals=animals,
    )


def opponent_change(
    previous: OpponentSnapshot | None, current: OpponentSnapshot
) -> OpponentChange:
    if previous is None:
        return OpponentChange()

    def deltas(before: dict[str, int], after: dict[str, int]) -> dict[str, int]:
        return {key: after.get(key, 0) - before.get(key, 0)
                for key in before.keys() | after.keys()
                if after.get(key, 0) != before.get(key, 0)}

    return OpponentChange(
        money_delta=current.money - previous.money,
        hands_delta=current.hands - previous.hands,
        unlocked_land_delta=current.unlocked_land - previous.unlocked_land,
        crop_deltas=deltas(previous.crops, current.crops),
        structure_deltas=deltas(previous.structures, current.structures),
        animal_deltas=deltas(previous.animals, current.animals),
    )


@dataclass
class EpisodeMemory:
    last_step: int = -1
    observations: int = 0
    previous_prices: dict[str, int] = field(default_factory=dict)
    price_changes: dict[str, int] = field(default_factory=dict)
    opponent_money: list[float] = field(default_factory=list)
    action_counts: dict[str, int] = field(default_factory=dict)
    opponent_snapshot: OpponentSnapshot | None = None
    opponent_change: OpponentChange = field(default_factory=OpponentChange)
    active_strategy: str = "EXTENDED"
    pending_strategy: str | None = None
    pending_strategy_count: int = 0
    strategy_switches: int = 0
    previous_own_plants: dict[tuple[int, int], str] = field(default_factory=dict)
    crop_deaths: dict[str, int] = field(default_factory=dict)
    land_unlock_days: dict[str, int] = field(default_factory=dict)
    daily_money: dict[int, float] = field(default_factory=dict)
    strategic_plan_day: int = -1
    strategic_plan_name: str = "baseline_v5"
    strategic_plan_scores: dict[str, float] = field(default_factory=dict)
    # Experimental long-horizon route state.  Kept opaque here to avoid making
    # episode memory depend on a particular strategy implementation.
    strategic_commitment: Any | None = None
    daily_task_budget: dict[str, int] = field(default_factory=dict)
    market_purchase_day: int = -1
    animal_purchases_today: dict[str, int] = field(default_factory=dict)
    # Optional analysis collector. It is never consulted by policy or planner.
    execution_trace: Any | None = None
    compiled_stage_name: str = "unknown"
    # A compiled route may delay investment until its cash gate opens.  Keep
    # the committed phase index in episode memory so a short-lived cash dip
    # cannot make the route jump back to bootstrap and abandon an investment
    # chain halfway through.
    compiled_phase_index: int = 0
    task_queue: PersistentTaskQueue = field(default_factory=PersistentTaskQueue)
    # V4 state is deliberately opaque so legacy agents do not depend on the
    # experimental compiler/executor implementation.
    v4_strategy_memory: Any | None = None
    v4_execution_memory: Any | None = None
    v4_allowed_task_kinds: tuple[str, ...] = ()

    def reset(self) -> None:
        self.last_step = -1
        self.observations = 0
        self.previous_prices.clear()
        self.price_changes.clear()
        self.opponent_money.clear()
        self.action_counts.clear()
        self.opponent_snapshot = None
        self.opponent_change = OpponentChange()
        self.active_strategy = "EXTENDED"
        self.pending_strategy = None
        self.pending_strategy_count = 0
        self.strategy_switches = 0
        self.previous_own_plants.clear()
        self.crop_deaths.clear()
        self.land_unlock_days.clear()
        self.daily_money.clear()
        self.strategic_plan_day = -1
        self.strategic_plan_name = "baseline_v5"
        self.strategic_plan_scores.clear()
        self.strategic_commitment = None
        self.daily_task_budget.clear()
        self.market_purchase_day = -1
        self.animal_purchases_today.clear()
        self.execution_trace = None
        self.compiled_stage_name = "unknown"
        self.compiled_phase_index = 0
        self.task_queue.clear()
        self.v4_strategy_memory = None
        self.v4_execution_memory = None
        self.v4_allowed_task_kinds = ()

    def confirm_strategy(
        self, desired: str, *, confirmations: int = 3, immediate: bool = False
    ) -> str:
        """Apply hysteresis so noisy public signals do not thrash policies."""
        if desired == self.active_strategy:
            self.pending_strategy = None
            self.pending_strategy_count = 0
            return self.active_strategy
        if immediate:
            self.active_strategy = desired
            self.pending_strategy = None
            self.pending_strategy_count = 0
            self.strategy_switches += 1
            return self.active_strategy
        if self.pending_strategy != desired:
            self.pending_strategy = desired
            self.pending_strategy_count = 1
        else:
            self.pending_strategy_count += 1
        if self.pending_strategy_count >= max(1, confirmations):
            self.active_strategy = desired
            self.pending_strategy = None
            self.pending_strategy_count = 0
            self.strategy_switches += 1
        return self.active_strategy

    def observe(self, obs: dict[str, Any]) -> None:
        step = int(obs.get("step", int(obs.get("day", 0)) * 24
                           + int(obs.get("hour", 0))))
        if self.last_step >= 0 and step <= self.last_step:
            self.reset()
        prices = {item: int(price) for item, price in
                  obs.get("market", {}).get("prices", {}).items()}
        self.price_changes = {
            item: price - self.previous_prices.get(item, price)
            for item, price in prices.items()
        }
        self.previous_prices = prices
        current_opponent = observe_opponent(obs)
        self.opponent_change = opponent_change(
            self.opponent_snapshot, current_opponent
        )
        self.opponent_snapshot = current_opponent
        self.opponent_money.append(current_opponent.money)
        player = int(obs.get("player", 0))
        farms = obs.get("farms", [])
        own = farms[player] if len(farms) > player else {}
        current_plants: dict[tuple[int, int], str] = {}
        weed_positions: set[tuple[int, int]] = set()
        for y, row in enumerate(own.get("tiles", [])):
            for x, tile in enumerate(row):
                if isinstance(tile, dict) and tile.get("kind") == "PLANT":
                    current_plants[(x, y)] = str(tile.get("crop", "UNKNOWN"))
                elif isinstance(tile, dict) and tile.get("kind") == "WEED":
                    weed_positions.add((x, y))
        for position, crop in self.previous_own_plants.items():
            if position in weed_positions:
                self.crop_deaths[crop] = self.crop_deaths.get(crop, 0) + 1
        self.previous_own_plants = current_plants
        day = int(obs.get("day", 0))
        if day != self.market_purchase_day:
            self.market_purchase_day = day
            self.animal_purchases_today.clear()
        self.daily_money[day] = float(own.get("money", 0.0))
        for quadrant in own.get("unlocked_quadrants", []):
            self.land_unlock_days.setdefault(str(quadrant), day)
        self.last_step = step
        self.observations += 1

    def record_submission(self, submission: dict[str, Any]) -> None:
        actions = [submission.get("farmer", ["PASS"]),
                   *submission.get("hands", []),
                   *submission.get("market", [])]
        for action in actions:
            if isinstance(action, list) and action:
                operation = str(action[0])
                self.action_counts[operation] = self.action_counts.get(operation, 0) + 1
                if operation == "BUY_ANIMAL" and len(action) >= 3:
                    animal = str(action[1])
                    self.animal_purchases_today[animal] = (
                        self.animal_purchases_today.get(animal, 0)
                        + max(0, int(action[2]))
                    )


_MEMORIES: dict[int, EpisodeMemory] = {}


def memory_for_player(player: int) -> EpisodeMemory:
    return _MEMORIES.setdefault(player, EpisodeMemory())
