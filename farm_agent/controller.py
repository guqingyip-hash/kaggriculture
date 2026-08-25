"""Observation adapter and public Agent controller."""

from dataclasses import dataclass
from typing import Any

from .models import Action, FarmPolicy, Position, Tile
from .planning import assign_unit_actions, market_actions


@dataclass(frozen=True)
class AgentState:
    tiles: list[list[Tile]]
    positions: list[Position]
    inventories: list[dict[str, int]]
    seeds: dict[str, int]
    shed: dict[str, int]
    money: float
    hires_today: int
    day: int
    hour: int

    @classmethod
    def from_observation(cls, obs: dict[str, Any]) -> "AgentState":
        player = int(obs["player"])
        farm = obs["farms"][player]
        private = obs.get("private", {})
        farmer = (int(farm["farmer"][0]), int(farm["farmer"][1]))
        hands = [
            (int(hand[0]), int(hand[1]))
            for hand in farm.get("hands", [])
        ]
        return cls(
            tiles=farm["tiles"],
            positions=[farmer, *hands],
            inventories=private.get("inventories", []),
            seeds=private.get("seeds", {}),
            shed=private.get("shed", {}),
            money=float(farm["money"]),
            hires_today=int(farm.get("hires_today", 0)),
            day=int(obs.get("day", 0)),
            hour=int(obs.get("hour", 0)),
        )


def agent_with_policy(obs: dict[str, Any], policy: FarmPolicy) -> dict[str, list[Any]]:
    state = AgentState.from_observation(obs)
    unit_actions: list[Action] = assign_unit_actions(
        tiles=state.tiles,
        positions=state.positions,
        inventories=state.inventories,
        seeds=state.seeds,
        day=state.day,
        policy=policy,
    )
    return {
        "farmer": unit_actions[0],
        "hands": unit_actions[1:],
        "market": market_actions(
            money=state.money,
            shed=state.shed,
            seeds=state.seeds,
            tiles=state.tiles,
            day=state.day,
            hour=state.hour,
            hires_today=state.hires_today,
            policy=policy,
        ),
    }

