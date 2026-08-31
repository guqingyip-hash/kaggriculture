"""Opt-in, action-neutral scheduler decision traces for execution research."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

from .models import Action, FarmPolicy
from .state import AgentState
from .tasks import PersistentTaskQueue


@dataclass(frozen=True)
class SchedulerDecision:
    step: int
    day: int
    hour: int
    stage_name: str
    generated_tasks: int
    assigned_tasks: int
    feasible_assignments: int
    assignments: tuple[dict[str, Any], ...]
    unit_actions: tuple[tuple[Any, ...], ...]


@dataclass
class ExecutionTrace:
    """In-memory collector; it never participates in action selection."""

    decisions: list[SchedulerDecision] = field(default_factory=list)

    def reset(self) -> None:
        self.decisions.clear()

    def record_scheduler_decision(
        self,
        *,
        state: AgentState,
        policy: FarmPolicy,
        queue: PersistentTaskQueue,
        actions: list[Action],
        stage_name: str = "unknown",
    ) -> None:
        assignment_rows = []
        for unit, task_id in sorted(queue.assignments.items()):
            task = queue.tasks.get(task_id)
            if task is None:
                continue
            assignment_rows.append({
                "unit": unit,
                "task_id": task.task_id,
                "kind": task.kind,
                "target": list(task.target),
                "value": task.value,
                "deadline_step": task.deadline_step,
                "required_item": task.required_item,
            })
        self.decisions.append(SchedulerDecision(
            step=state.day * 24 + state.hour,
            day=state.day,
            hour=state.hour,
            stage_name=stage_name,
            generated_tasks=len(queue.tasks),
            assigned_tasks=len(assignment_rows),
            feasible_assignments=len(assignment_rows),
            assignments=tuple(assignment_rows),
            unit_actions=tuple(tuple(action) for action in actions),
        ))

    def summary(self, *, include_decisions: bool = True) -> dict[str, Any]:
        operations: Counter[str] = Counter()
        task_kinds: Counter[str] = Counter()
        assigned = 0
        for decision in self.decisions:
            assigned += decision.assigned_tasks
            task_kinds.update(str(row["kind"]) for row in decision.assignments)
            operations.update(
                str(action[0]) if action else "EMPTY"
                for action in decision.unit_actions
            )
        decision_count = len(self.decisions)
        result = {
            "trace_schema": "scheduler_decision_trace_v1",
            "decision_steps": decision_count,
            "generated_tasks_total": sum(item.generated_tasks for item in self.decisions),
            "assigned_tasks_total": assigned,
            "mean_assigned_tasks_per_step": round(assigned / decision_count, 4) if decision_count else 0.0,
            "assigned_task_kinds": dict(sorted(task_kinds.items())),
            "emitted_operations": dict(sorted(operations.items())),
        }
        if include_decisions:
            result["decisions"] = [asdict(item) for item in self.decisions]
        return result
