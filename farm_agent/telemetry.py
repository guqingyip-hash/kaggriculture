"""Pure observation/action serialization for offline experiments and datasets."""

from collections import Counter
from typing import Any

from .validation import CROPS


def _tile_counts(tiles: list[list[Any]]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for row in tiles:
        for tile in row:
            if tile == "LOCKED":
                counts["LOCKED"] += 1
            elif tile is None:
                counts["EMPTY"] += 1
            elif isinstance(tile, dict):
                kind = str(tile.get("kind", "UNKNOWN"))
                counts[kind] += 1
                if kind == "PLANT":
                    counts[f"CROP_{tile.get('crop', 'UNKNOWN')}"] += 1
                animal = tile.get("animal")
                if animal:
                    counts[f"ANIMAL_{animal}"] += 1
    return dict(sorted(counts.items()))


def _farm_features(farm: dict[str, Any]) -> dict[str, Any]:
    return {
        "money": float(farm.get("money", 0.0)),
        "hands": len(farm.get("hands", [])),
        "hires_today": int(farm.get("hires_today", 0)),
        "unlocked_quadrants": list(farm.get("unlocked_quadrants", [])),
        "tile_counts": _tile_counts(farm.get("tiles", [])),
    }


def observation_features(obs: dict[str, Any]) -> dict[str, Any]:
    """Return JSON-safe state features without exposing local paths."""
    player = int(obs.get("player", 0))
    farms = obs.get("farms", [])
    own = farms[player] if len(farms) > player else {}
    opponent_index = 1 - player
    opponent = farms[opponent_index] if len(farms) > opponent_index else {}
    private = obs.get("private", {}) or {}
    market = obs.get("market", {}) or {}
    return {
        "step": int(obs.get("step", int(obs.get("day", 0)) * 24 + int(obs.get("hour", 0)))),
        "day": int(obs.get("day", 0)),
        "hour": int(obs.get("hour", 0)),
        "player": player,
        "own": _farm_features(own),
        "opponent": _farm_features(opponent),
        "market_prices": {
            str(key): int(value)
            for key, value in (market.get("prices", {}) or {}).items()
        },
        "market_inventory": {
            str(key): int(value)
            for key, value in (market.get("inventory", {}) or {}).items()
        },
        "town_shops": list((obs.get("town", {}) or {}).get("unlocked_shops", [])),
        "shed": {
            str(key): int(value)
            for key, value in (private.get("shed", {}) or {}).items()
        },
        "seeds": {
            crop: int((private.get("seeds", {}) or {}).get(crop, 0))
            for crop in sorted(CROPS)
        },
    }


def action_features(action: dict[str, Any]) -> dict[str, Any]:
    """Normalize a submission into a stable JSON-safe record."""
    return {
        "farmer": list(action.get("farmer", ["PASS"])),
        "hands": [list(item) for item in action.get("hands", [])],
        "market": [list(item) for item in action.get("market", [])],
    }


def town_signature(obs: dict[str, Any]) -> str:
    shops = (obs.get("town", {}) or {}).get("unlocked_shops", [])
    counts = Counter(str(shop) for shop in shops)
    return "|".join(f"{name}:{counts[name]}" for name in sorted(counts)) or "NONE"
