"""Typed adapter from the Kaggriculture observation contract."""

from dataclasses import dataclass
from typing import Any

from .models import Position, Tile


@dataclass(frozen=True)
class AgentState:
    player: int
    tiles: list[list[Tile]]
    positions: list[Position]
    inventories: list[dict[str, int]]
    seeds: dict[str, int]
    shed: dict[str, int]
    money: float
    hires_today: int
    day: int
    hour: int
    market_prices: dict[str, int]
    market_inventory: dict[str, int]
    unlocked_shops: tuple[str, ...]
    unlocked_quadrants: tuple[str, ...] = ("NW",)

    @classmethod
    def from_observation(cls, obs: dict[str, Any]) -> "AgentState":
        player = int(obs["player"])
        farm = obs["farms"][player]
        private = obs.get("private", {})
        farmer = (int(farm["farmer"][0]), int(farm["farmer"][1]))
        hands = [(int(hand[0]), int(hand[1]))
                 for hand in farm.get("hands", [])]
        market = obs.get("market", {})
        return cls(
            player=player,
            tiles=farm["tiles"],
            positions=[farmer, *hands],
            inventories=private.get("inventories", []),
            seeds=private.get("seeds", {}),
            shed=private.get("shed", {}),
            money=float(farm["money"]),
            hires_today=int(farm.get("hires_today", 0)),
            day=int(obs.get("day", 0)),
            hour=int(obs.get("hour", 0)),
            market_prices=market.get("prices", {}),
            market_inventory=market.get("inventory", {}),
            unlocked_shops=tuple(obs.get("town", {}).get("unlocked_shops", [])),
            unlocked_quadrants=tuple(farm.get("unlocked_quadrants", ("NW",))),
        )
