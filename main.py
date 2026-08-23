"""Minimal Kaggriculture agent used to verify the submission contract.

This intentionally performs no farming yet. It gives us a known-safe starting
point before we add state parsing, planning, routing, and economic decisions.
"""

from typing import Any


def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
    """Return one valid no-op action for every controlled unit."""
    player = obs["player"]
    step = obs.get("step", 0)
    day = obs.get("day", 0)
    hour = obs.get("hour", 0)
    farm = obs["farms"][player]
    private = obs.get("private", {})

    inventories = private.get("inventories", [])
    farmer_inventory = inventories[0] if inventories else {}
    carried_wheat = farmer_inventory.get("WHEAT", 0)
    shed = private.get("shed", {})
    stored_wheat = shed.get("WHEAT", 0)

    seeds = private.get("seeds", {})
    wheat_seed_count = seeds.get("WHEAT", 0)
    money = farm["money"]
    farmer_position = farm["farmer"]
    x,y = farmer_position
    current_tile = farm["tiles"][y][x]


    if step in (0, 1, 2, 3,24,48,49,72,73,96,97,98,99,100):
        print(f"Player {player} starting day {day} hour {hour} with ${money} at {farmer_position}")
        print(f"Current tile: {current_tile}")
        print(f"Private info: {private}")
        print(f"Wheat seeds: {wheat_seed_count}")
        print(f"Stored wheat: {stored_wheat}, carried wheat: {carried_wheat}")
    hand_actions = [["PASS"] for _ in farm.get("hands", [])]

    market_actions = []
    if step == 0 and wheat_seed_count == 0:
        market_actions.append(["BUY_SEED", "WHEAT", 1])
    if stored_wheat > 0:
        market_actions.append(["SELL", "WHEAT", stored_wheat])

    farmer_action = ["PASS"]
    if carried_wheat > 0:
        farmer_action = ["DROP"]
    elif current_tile is None and wheat_seed_count > 0:
        farmer_action = ["PLANT", "WHEAT"]
    elif isinstance(current_tile,dict):
        if current_tile.get("kind") == "PLANT" and not current_tile.get("watered_today", False):
            farmer_action = ["WATER"]
        elif current_tile.get("kind") == "PLANT":
            crop_age = day - current_tile.get("planted_day", day)
            if crop_age >= 4 and current_tile.get("yield_units", 0) > 0:
                farmer_action = ["HARVEST"]
            
    return {
        "farmer": farmer_action,
        "hands": hand_actions,
        "market": market_actions,
    }
