"""Small in-process episode memory with no filesystem side effects."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class EpisodeMemory:
    last_step: int = -1
    observations: int = 0
    previous_prices: dict[str, int] = field(default_factory=dict)
    price_changes: dict[str, int] = field(default_factory=dict)
    opponent_money: list[float] = field(default_factory=list)
    action_counts: dict[str, int] = field(default_factory=dict)

    def reset(self) -> None:
        self.last_step = -1
        self.observations = 0
        self.previous_prices.clear()
        self.price_changes.clear()
        self.opponent_money.clear()
        self.action_counts.clear()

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
        player = int(obs.get("player", 0))
        rivals = [float(farm.get("money", 0))
                  for i, farm in enumerate(obs.get("farms", []))
                  if i != player and isinstance(farm, dict)]
        self.opponent_money.append(rivals[0] if rivals else 0.0)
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


_MEMORIES: dict[int, EpisodeMemory] = {}


def memory_for_player(player: int) -> EpisodeMemory:
    return _MEMORIES.setdefault(player, EpisodeMemory())
