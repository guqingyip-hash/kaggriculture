"""Persistent value/deadline tasks and global unit-task matching."""

from dataclasses import dataclass, field
from typing import Any

from .board import crop_positions, empty_positions, manhattan_distance, weed_positions
from .economy_model import MARKET_PARAMS, projected_crop_profit
from .models import Action, FarmPolicy, Position, Tile
from .routing import next_route_action


@dataclass(frozen=True)
class Task:
    task_id: str
    kind: str
    target: Position
    deadline_step: int
    value: float
    action: tuple[Any, ...]
    crop: str | None = None


@dataclass
class PersistentTaskQueue:
    """Tasks survive across hours while their state predicate remains true."""

    tasks: dict[str, Task] = field(default_factory=dict)
    assignments: dict[int, str] = field(default_factory=dict)
    day: int = -1

    def clear(self) -> None:
        self.tasks.clear()
        self.assignments.clear()
        self.day = -1

    def refresh(
        self,
        *,
        tiles: list[list[Tile]],
        seeds: dict[str, int],
        day: int,
        hour: int,
        policy: FarmPolicy,
        prices: dict[str, int] | None = None,
    ) -> None:
        if day != self.day:
            self.assignments.clear()
            self.day = day
        updated = generate_tasks(
            tiles=tiles,
            seeds=seeds,
            day=day,
            hour=hour,
            policy=policy,
            prices=prices or {},
        )
        self.tasks = {task.task_id: task for task in updated}
        self.assignments = {
            unit: task_id
            for unit, task_id in self.assignments.items()
            if task_id in self.tasks
        }

    def assign(
        self,
        *,
        positions: list[Position],
        current_step: int,
        persistent_bonus: float,
    ) -> dict[int, Task]:
        """Globally greedily match the best unit-task edges.

        All unit-task utilities are compared in one list, so a valuable urgent
        task can claim its closest unit instead of being hidden by unit order.
        """
        edges: list[tuple[float, int, str]] = []
        for unit, position in enumerate(positions):
            previous = self.assignments.get(unit)
            for task in self.tasks.values():
                distance = manhattan_distance(position, task.target)
                remaining = max(0, task.deadline_step - current_step)
                urgency = 240.0 / (remaining + 1)
                continuity = persistent_bonus if previous == task.task_id else 0.0
                utility = task.value + urgency + continuity - 4.0 * distance
                edges.append((utility, unit, task.task_id))
        edges.sort(reverse=True)

        selected: dict[int, Task] = {}
        used_tasks: set[str] = set()
        used_targets: set[Position] = set()
        for utility, unit, task_id in edges:
            task = self.tasks[task_id]
            if utility <= 0:
                continue
            if unit in selected or task_id in used_tasks or task.target in used_targets:
                continue
            selected[unit] = task
            used_tasks.add(task_id)
            used_targets.add(task.target)
        self.assignments = {
            unit: task.task_id for unit, task in selected.items()
        }
        return selected

    @staticmethod
    def action_for(
        task: Task, *, position: Position, tiles: list[list[Tile]]
    ) -> Action:
        if position == task.target:
            return list(task.action)
        return next_route_action(tiles, position, task.target)


def _task(
    kind: str,
    target: Position,
    *,
    deadline: int,
    value: float,
    action: tuple[Any, ...],
    crop: str | None = None,
) -> Task:
    suffix = f":{crop}" if crop else ""
    return Task(
        task_id=f"{kind}:{target[0]}:{target[1]}{suffix}",
        kind=kind,
        target=target,
        deadline_step=deadline,
        value=float(value),
        action=action,
        crop=crop,
    )


def generate_tasks(
    *,
    tiles: list[list[Tile]],
    seeds: dict[str, int],
    day: int,
    hour: int,
    policy: FarmPolicy,
    prices: dict[str, int],
) -> list[Task]:
    tasks: list[Task] = []
    end_of_day = day * 24 + 23
    crop_plans = {plan.crop: plan for plan in policy.crops}
    for y, row in enumerate(tiles):
        for x, tile in enumerate(row):
            if not isinstance(tile, dict):
                continue
            position = (x, y)
            if tile.get("kind") == "PLANT":
                crop = str(tile.get("crop"))
                plan = crop_plans.get(crop)
                if plan is None:
                    continue
                price = int(prices.get(crop, MARKET_PARAMS[crop][0]))
                if not tile.get("watered_today", False):
                    tasks.append(_task(
                        "WATER",
                        position,
                        deadline=end_of_day,
                        value=max(100.0, price * max(1, int(tile.get("yield_units", 1)))),
                        action=("WATER",),
                        crop=crop,
                    ))
                    continue
                age = day - int(tile.get("planted_day", day))
                units = int(tile.get("yield_units", 0))
                if age >= plan.harvest_age_days and units > 0:
                    tasks.append(_task(
                        "HARVEST",
                        position,
                        deadline=end_of_day + 24,
                        value=price * units,
                        action=("HARVEST",),
                        crop=crop,
                    ))

    for position in weed_positions(tiles):
        tasks.append(_task(
            "DIG",
            position,
            deadline=end_of_day + 48,
            value=18.0,
            action=("DIG",),
        ))

    available = empty_positions(tiles)
    used_positions: set[Position] = set()
    for plan in policy.crops:
        if day > plan.last_planting_day:
            continue
        active = len(crop_positions(tiles, plan.crop))
        count = min(
            max(0, plan.target_plots - active),
            max(0, int(seeds.get(plan.crop, 0))),
        )
        price = int(prices.get(plan.crop, MARKET_PARAMS[plan.crop][0]))
        margin = projected_crop_profit(
            plan,
            current_price=price,
            remaining_days=max(0, 30 - day),
        )
        selected = [
            position for position in available if position not in used_positions
        ][:count]
        for position in selected:
            used_positions.add(position)
            tasks.append(_task(
                "PLANT",
                position,
                deadline=end_of_day,
                value=max(30.0, margin),
                action=("PLANT", plan.crop),
                crop=plan.crop,
            ))
    return tasks
