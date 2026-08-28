"""Task-level action-chain interface for later hierarchical optimization.

Chains are deliberately declarative: they rank compatible persistent tasks
rather than hard-code a fragile sequence of primitive movements.  Existing
planning remains the sole executor until a chain passes controlled ablation.
"""

from dataclasses import dataclass
from typing import Iterable, Protocol, TypeVar


class ChainTask(Protocol):
    kind: str
    value: float
    deadline_step: int
    task_id: str


TaskT = TypeVar("TaskT", bound=ChainTask)


@dataclass(frozen=True)
class ActionChain:
    name: str
    task_kinds: tuple[str, ...]
    priority_multiplier: float = 1.0

    def accepts(self, task_kind: str) -> bool:
        return task_kind in self.task_kinds

    def select(self, tasks: Iterable[TaskT]) -> TaskT | None:
        candidates = [task for task in tasks if self.accepts(task.kind)]
        if not candidates:
            return None
        return max(
            candidates,
            key=lambda task: (self.priority_multiplier * task.value, -task.deadline_step, task.task_id),
        )


DEFAULT_ACTION_CHAINS = (
    ActionChain("feed_herd", ("FEED",), 1.35),
    ActionChain("service_animals", ("ANIMAL_HARVEST", "COLLECT_FERTILIZER", "CARE"), 1.15),
    ActionChain("recover_crops", ("WATER", "HARVEST"), 1.10),
    ActionChain("plant_and_grow", ("PLANT",), 1.0),
    ActionChain("clear_capacity", ("DIG",), 0.65),
)


def chain_priority_multiplier(task_kind: str) -> float:
    """Return the explicit chain value multiplier for one task kind.

    Tasks outside the declarative chain vocabulary retain their original
    utility.  This makes the experimental scheduler conservative: it only
    changes ordering where we have named a semantic production chain.
    """
    for chain in DEFAULT_ACTION_CHAINS:
        if chain.accepts(task_kind):
            return chain.priority_multiplier
    return 1.0


def select_chain_task(
    chains: Iterable[ActionChain], tasks: Iterable[TaskT]
) -> tuple[ActionChain, TaskT] | None:
    """Choose the highest chain-weighted available task, with deterministic ties."""
    task_list = list(tasks)
    choices = []
    for chain in chains:
        task = chain.select(task_list)
        if task is not None:
            choices.append((chain.priority_multiplier * task.value, -task.deadline_step, chain.name, chain, task))
    if not choices:
        return None
    _, _, _, chain, task = max(choices)
    return chain, task
